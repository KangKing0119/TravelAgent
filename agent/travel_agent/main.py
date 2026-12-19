import json
import logging
import os
import sqlite3
import sys
from collections.abc import Generator, Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Annotated

from anyio import CancelScope, to_thread
from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import StreamingResponse
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from starlette.types import Receive, Scope, Send

if __name__ == "__main__" and not __package__:
    # 直接运行 main.py 时，相对导入需要包名和上一级目录。
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "travel_agent"

from .catalog import CITIES, UNSUPPORTED_DESTINATION, destination_name
from .models import PlanningError, PlanRequest
from .retrieval import DEFAULT_COLLECTION, Retrieval
from .travel_mcp import TravelTools, create_mcp
from .workflow import create_graph

AGENT_DIR = Path(__file__).resolve().parent.parent
LOGGER = logging.getLogger(__name__)


@contextmanager
def checkpointer() -> Iterator[SqliteSaver | PostgresSaver]:
    if dsn := os.getenv("CHECKPOINT_POSTGRES_DSN"):
        with PostgresSaver.from_conn_string(dsn) as saver:
            saver.setup()
            yield saver
        return

    database = Path(os.getenv("CHECKPOINT_SQLITE_PATH", AGENT_DIR / ".data" / "checkpoints.sqlite3"))
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, check_same_thread=False, timeout=10)) as connection:
        yield SqliteSaver(connection)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = dotenv_values(AGENT_DIR.parent / ".env", encoding="utf-8-sig", interpolate=False)
    uri = (
        os.getenv("TRAVEL_MILVUS_URI") or os.getenv("MILVUS_URI") or settings.get("MILVUS_URI") or ""
    ).strip()
    if not uri:
        uri = str(AGENT_DIR / ".data" / "guide-vectors.db")
    elif "://" not in uri:
        uri = str(AGENT_DIR.parent / uri)
    token = (os.getenv("MILVUS_TOKEN") or settings.get("MILVUS_TOKEN") or "").strip()
    collection = (os.getenv("MILVUS_COLLECTION") or settings.get("MILVUS_COLLECTION") or "").strip()
    amap_key = os.getenv("AMAP_MCP_KEY", settings.get("AMAP_MCP_KEY") or "").strip()

    travel_tools = TravelTools(amap_key)
    mcp = create_mcp(travel_tools)
    app.state.travel_tools = travel_tools
    app.state.mcp_endpoint = mcp.streamable_http_app()
    async with mcp.session_manager.run():
        retrieval = Retrieval(uri, token, collection or DEFAULT_COLLECTION)
        with checkpointer() as saver, closing(retrieval):
            app.state.retrieval = retrieval
            app.state.graph = create_graph(saver, retrieval, places=travel_tools)
            # 同一行程的请求要串行写入检查点。共用一组锁，避免锁的数量随行程数增长。
            app.state.thread_locks = [Lock() for _ in range(64)]
            yield


app = FastAPI(title="旅游规划 Agent", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/destinations")
def destinations():
    return {
        "destinations": [
            {"name": city.name, "summary": city.summary, "tags": city.tags} for city in CITIES.values()
        ]
    }


async def resolve_city(request: Request, city: str) -> str:
    if city in CITIES:
        return city
    try:
        guide = await request.app.state.travel_tools.fetch_city(city)
    except PlanningError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    if guide is None:
        raise HTTPException(status_code=404, detail=UNSUPPORTED_DESTINATION)
    request.app.state.retrieval.ingest(guide)
    return city


@app.get("/destinations/{destination}/context")
async def destination_context(
    request: Request,
    destination: Annotated[str, PathParam(min_length=1, max_length=60)],
    start_date: Annotated[date | None, Query(alias="startDate")] = None,
    days: Annotated[int, Query(ge=1, le=14)] = 3,
):
    city = await resolve_city(request, destination_name(destination))
    return await request.app.state.travel_tools.destination_context(city, start_date, days)


def line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


def events(payload: PlanRequest, request: Request) -> Generator[str, None, None]:
    final_event = None
    locks = request.app.state.thread_locks
    thread_lock = locks[hash(payload.threadId) % len(locks)]
    try:
        with thread_lock:
            for channel, chunk in request.app.state.graph.stream(
                {
                    "request": payload.model_dump(mode="json"),
                    "plan": None,
                },
                config={"configurable": {"thread_id": payload.threadId}},
                stream_mode=["custom", "updates"],
                durability="sync",
            ):
                if channel == "custom":
                    yield line(chunk)
                elif channel == "updates" and "finish" in chunk:
                    result = chunk["finish"]
                    final_event = {
                        "type": "result",
                        "plan": result["plan"],
                        "requirements": result["requirements"],
                    }

        # 迭代结束后检查点才写完，此时客户端可以基于这版行程继续修改。
        if final_event:
            yield line(final_event)
        else:
            yield line({"type": "error", "message": "规划流程未返回行程，请重试。"})
    except PlanningError as exc:
        yield line({"type": "error", "message": str(exc)})
    except Exception:
        LOGGER.exception("An itinerary run failed")
        yield line({"type": "error", "message": "规划服务暂时出错，请稍后重试。"})


class PlanStreamResponse(StreamingResponse):
    def __init__(self, chunks: Generator[str, None, None]) -> None:
        super().__init__(
            chunks,
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
        self.chunks = chunks

    async def stream_response(self, send: Send) -> None:
        try:
            await super().stream_response(send)
        finally:
            # 客户端断开也要关掉生成器，否则同一把锁上的请求会一直等。
            with CancelScope(shield=True):
                await to_thread.run_sync(self.chunks.close)


@app.post("/plan/stream", response_class=StreamingResponse)
def plan(payload: PlanRequest, request: Request):
    return PlanStreamResponse(events(payload, request))


class McpEndpoint:
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await scope["app"].state.mcp_endpoint(scope, receive, send)


app.add_route("/mcp", McpEndpoint())


if __name__ == "__main__":
    import uvicorn

    # Windows 下连接被对端重置时，Proactor 的关闭回调可能报错。
    loop = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
    uvicorn.run(app, host="127.0.0.1", port=8000, loop=loop)
