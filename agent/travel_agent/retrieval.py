import hashlib
import json
import logging
import math
import re
from collections import Counter
from pathlib import Path
from threading import Lock
from time import monotonic

from langchain_core.embeddings import Embeddings
from pymilvus import DataType, MilvusClient
from pymilvus.exceptions import MilvusException

from .catalog import CITIES, CURATED_CITIES, City, Place, Source, register_city

LOGGER = logging.getLogger(__name__)
DIMENSIONS = 384
DEFAULT_COLLECTION = "travel_guide_embeddings_v1"
DYNAMIC_COLLECTION = "travel_city_places_v1"
RPC_TIMEOUT = 5
RETRY_DELAY = 10
MAX_DYNAMIC_PLACES = 64

CONCEPTS = {
    "自然": ("山水", "公园", "山林", "山野", "湿地", "海岸", "风景"),
    "文化": ("人文", "古迹", "历史", "展馆", "博物馆", "老城", "街巷"),
    "摄影": ("拍照", "打卡", "摄影", "风景", "日落"),
    "室内": ("室内", "避雨", "雨天", "博物馆", "美术馆"),
    "美食": ("美食", "小吃", "吃饭", "逛吃", "地方菜"),
    "亲子": ("孩子", "家庭", "亲子", "带娃", "儿童"),
    "休闲": ("放松", "休闲", "慢游", "慢慢逛", "少走路"),
}


class LocalEmbeddings(Embeddings):
    """把相邻字符和旅行偏好映射到同一向量，供离线检索使用。"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        features: Counter[str] = Counter()
        for token in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower()):
            features.update(token[k : k + 2] for k in range(max(1, len(token) - 1)))

        for concept, words in CONCEPTS.items():
            if any(word in text for word in (concept, *words)):
                features[f"concept:{concept}"] += 3

        vector = [0.0] * DIMENSIONS
        for term, count in features.items():
            digest = hashlib.blake2b(term.encode(), digest_size=8).digest()
            index = int.from_bytes(digest, "little") % DIMENSIONS
            vector[index] += count if digest[-1] % 2 else -count

        norm = math.sqrt(sum(weight * weight for weight in vector))
        return [weight / norm for weight in vector] if norm else vector


class IncompleteMilvusIndex(RuntimeError):
    """Milvus 返回的景点与城市目录不一致。"""


class Retrieval:
    def __init__(
        self,
        uri: str | None = None,
        token: str | None = None,
        collection: str = DEFAULT_COLLECTION,
    ):
        self.uri = uri
        self.token = token
        self.collection = collection
        self.embeddings = LocalEmbeddings()
        self._lock = Lock()
        self._client: MilvusClient | None = None
        self._retry_after = 0.0
        # 地图查到的城市单独缓存，不参与内置攻略的版本计算。
        self._dynamic: dict[str, City] = {}
        self.vectors = {
            place.id: self.embeddings.embed_query(place.keywords)
            for name in CURATED_CITIES
            for place in CITIES[name].places
        }

        self.corpus = [
            (name, place.id, self.vectors[place.id])
            for name in CURATED_CITIES
            for place in CITIES[name].places
        ]
        # 版本号同时用于主键和查询条件，新旧版本可以共用一个集合。
        serialized = json.dumps(self.corpus, ensure_ascii=False, separators=(",", ":"))
        self.corpus_version = hashlib.sha256(serialized.encode()).hexdigest()

    def city(self, destination: str) -> City | None:
        if (city := CITIES.get(destination)) is not None:
            return city
        return self.load(destination)

    def search(self, destination: str, terms: str) -> tuple[list[str] | None, bool]:
        """返回排序后的景点 ID。第二项仅在 Milvus 不可用、改用本地排序时为 True。"""
        city = self.city(destination)
        if city is None:
            return None, False

        places = city.places
        query = self.embeddings.embed_query(terms)
        if not any(query):
            return [place.id for place in places], False
        if self.uri:
            ids = self._milvus_search(city, query)
            if ids is not None:
                return ids, False

        ranked = sorted(
            places,
            key=lambda place: -sum(
                weight * term for weight, term in zip(self.vectors[place.id], query)
            ),
        )
        return [place.id for place in ranked], bool(self.uri)

    def load(self, destination: str) -> City | None:
        if (cached := self._dynamic.get(destination)) is not None:
            return cached
        if not self.uri:
            return None

        with self._lock:
            if monotonic() < self._retry_after:
                return None
            try:
                client = self._client or self._connect_and_sync()
                rows = client.query(
                    collection_name=DYNAMIC_COLLECTION,
                    filter=f"city == {json.dumps(destination, ensure_ascii=False)}",
                    output_fields=["place_id", "rank", "city_payload", "place_payload"],
                    limit=MAX_DYNAMIC_PLACES,
                    consistency_level="Strong",
                    timeout=RPC_TIMEOUT,
                )
            except (MilvusException, ImportError, OSError, RuntimeError, ValueError) as exc:
                LOGGER.warning("Milvus city lookup failed (%s).", type(exc).__name__)
                self._close_client()
                self._retry_after = monotonic() + RETRY_DELAY
                return None

        city = self._rebuild(destination, rows)
        return self._remember(city) if city else None

    def ingest(self, city: City) -> City:
        # 先更新本地目录，Milvus 写入失败时仍能继续排期。
        self._remember(city)
        if not self.uri:
            return city

        meta = json.dumps(
            {
                "summary": city.summary,
                "tags": list(city.tags),
                "hotel_area": city.hotel_area,
                "lunch": city.lunch,
                "dinner": city.dinner,
                "sources": [
                    {
                        "id": source.id,
                        "title": source.title,
                        "url": source.url,
                        "updatedAt": source.updatedAt,
                    }
                    for source in city.sources
                ],
            },
            ensure_ascii=False,
        )
        rows = [
            {
                "entry_id": hashlib.sha256(f"{city.name}:{place.id}".encode()).hexdigest(),
                "city": city.name,
                "place_id": place.id,
                "rank": rank,
                "city_payload": meta,
                "place_payload": json.dumps(
                    {
                        "id": place.id,
                        "name": place.name,
                        "area": place.area,
                        "description": place.description,
                        "tags": list(place.tags),
                        "minutes": place.minutes,
                        "ticket": place.ticket,
                        "sources": list(place.sources),
                        "closed_days": list(place.closed_days),
                        "hours": list(place.hours),
                    },
                    ensure_ascii=False,
                ),
                "vector": self.vectors[place.id],
            }
            for rank, place in enumerate(city.places)
        ]

        with self._lock:
            if monotonic() < self._retry_after:
                return city
            try:
                client = self._client or self._connect_and_sync()
                client.upsert(collection_name=DYNAMIC_COLLECTION, data=rows, timeout=RPC_TIMEOUT)
            except (MilvusException, ImportError, OSError, RuntimeError, ValueError) as exc:
                LOGGER.warning("Milvus city cache write failed (%s).", type(exc).__name__)
                self._close_client()
                self._retry_after = monotonic() + RETRY_DELAY
        return city

    def close(self) -> None:
        with self._lock:
            self._close_client()

    def _remember(self, city: City) -> City:
        register_city(city, city.sources)
        self._dynamic[city.name] = city
        for place in city.places:
            if place.id not in self.vectors:
                self.vectors[place.id] = self.embeddings.embed_query(place.keywords)
        return city

    def _rebuild(self, destination: str, rows: list[dict]) -> City | None:
        if not rows:
            return None
        try:
            meta = json.loads(rows[0]["city_payload"])
            meta["tags"] = tuple(meta.get("tags") or ())
            meta["sources"] = tuple(Source(**record) for record in meta.get("sources") or ())

            places = []
            for row in sorted(rows, key=lambda row: row.get("rank", 0)):
                fields = json.loads(row["place_payload"])
                for name in ("tags", "sources", "closed_days", "hours"):
                    if name in fields:
                        fields[name] = tuple(fields[name])
                places.append(Place(**fields))
        except (KeyError, TypeError, ValueError):
            LOGGER.warning("Milvus city payload for %s is unreadable.", destination)
            return None
        if not places:
            return None
        return City(name=destination, places=tuple(places), **meta)

    def _close_client(self) -> None:
        if self._client is None:
            return
        client, self._client = self._client, None
        try:
            client.close()
        except (MilvusException, OSError, RuntimeError):
            LOGGER.debug("Milvus client disconnected before closing.")

    def _milvus_search(self, city: City, query: list[float]) -> list[str] | None:
        places = city.places
        dynamic = city.name in self._dynamic
        with self._lock:
            if monotonic() < self._retry_after:
                return None
            try:
                client = self._client or self._connect_and_sync()
                scope = f"city == {json.dumps(city.name, ensure_ascii=False)}"
                if not dynamic:
                    scope += f' and corpus_version == "{self.corpus_version}"'

                results = client.search(
                    collection_name=DYNAMIC_COLLECTION if dynamic else self.collection,
                    data=[query],
                    anns_field="vector",
                    filter=scope,
                    limit=len(places),
                    output_fields=["place_id", "rank"],
                    search_params={"metric_type": "COSINE", "params": {}},
                    consistency_level="Strong",
                    timeout=RPC_TIMEOUT,
                )
                # 相似度相同时沿用攻略顺序，与本地排序保持一致。
                hits = sorted(
                    results[0] if results else [],
                    key=lambda hit: (-hit["distance"], hit["entity"]["rank"]),
                )
                ids = [hit["entity"]["place_id"] for hit in hits]
                if len(ids) != len(places) or set(ids) != {place.id for place in places}:
                    raise IncompleteMilvusIndex()
                return ids
            except (MilvusException, ImportError, OSError, RuntimeError, ValueError) as exc:
                LOGGER.warning(
                    "Milvus unavailable (%s); using the in-process guide index.",
                    type(exc).__name__,
                )
                self._close_client()
                self._retry_after = monotonic() + RETRY_DELAY
                return None

    def _connect_and_sync(self) -> MilvusClient:
        if self.uri.endswith(".db") and "://" not in self.uri:
            Path(self.uri).parent.mkdir(parents=True, exist_ok=True)
        self._client = client = MilvusClient(
            uri=self.uri, token=self.token or "", timeout=RPC_TIMEOUT
        )
        self._ensure_collection(
            client,
            self.collection,
            (
                ("entry_id", DataType.VARCHAR, {"max_length": 64, "is_primary": True}),
                ("place_id", DataType.VARCHAR, {"max_length": 128}),
                ("city", DataType.VARCHAR, {"max_length": 128}),
                ("corpus_version", DataType.VARCHAR, {"max_length": 64}),
                ("rank", DataType.INT64, {}),
                ("vector", DataType.FLOAT_VECTOR, {"dim": DIMENSIONS}),
            ),
        )
        self._ensure_collection(
            client,
            DYNAMIC_COLLECTION,
            (
                ("entry_id", DataType.VARCHAR, {"max_length": 64, "is_primary": True}),
                ("city", DataType.VARCHAR, {"max_length": 128}),
                ("place_id", DataType.VARCHAR, {"max_length": 128}),
                ("rank", DataType.INT64, {}),
                ("city_payload", DataType.VARCHAR, {"max_length": 2048}),
                ("place_payload", DataType.VARCHAR, {"max_length": 4096}),
                ("vector", DataType.FLOAT_VECTOR, {"dim": DIMENSIONS}),
            ),
        )

        entries = [
            {
                "entry_id": hashlib.sha256(f"{self.corpus_version}:{place_id}".encode()).hexdigest(),
                "place_id": place_id,
                "city": city,
                "corpus_version": self.corpus_version,
                "rank": rank,
                "vector": vector,
            }
            for rank, (city, place_id, vector) in enumerate(self.corpus)
        ]
        for start in range(0, len(entries), 256):
            batch = entries[start : start + 256]
            existing = client.get(
                collection_name=self.collection,
                ids=[entry["entry_id"] for entry in batch],
                output_fields=["entry_id"],
                consistency_level="Strong",
                timeout=RPC_TIMEOUT,
            )
            synced_ids = {entry["entry_id"] for entry in existing}
            missing = [entry for entry in batch if entry["entry_id"] not in synced_ids]
            if missing:
                client.upsert(collection_name=self.collection, data=missing, timeout=RPC_TIMEOUT)
        return client

    def _ensure_collection(
        self,
        client: MilvusClient,
        name: str,
        fields: tuple[tuple[str, DataType, dict], ...],
    ) -> None:
        # 多个进程可能同时初始化，创建失败后再查一次集合和索引。
        if not client.has_collection(name, timeout=RPC_TIMEOUT):
            schema = client.create_schema(auto_id=False, enable_dynamic_field=False)
            for field_name, data_type, options in fields:
                schema.add_field(field_name, data_type, **options)
            try:
                client.create_collection(
                    name,
                    schema=schema,
                    consistency_level="Strong",
                    timeout=RPC_TIMEOUT,
                )
            except MilvusException:
                if not client.has_collection(name, timeout=RPC_TIMEOUT):
                    raise

        if not client.list_indexes(name, field_name="vector", timeout=RPC_TIMEOUT):
            indexes = client.prepare_index_params()
            indexes.add_index(field_name="vector", index_type="FLAT", metric_type="COSINE")
            try:
                client.create_index(name, index_params=indexes, timeout=RPC_TIMEOUT)
            except MilvusException:
                if not client.list_indexes(name, field_name="vector", timeout=RPC_TIMEOUT):
                    raise
        client.load_collection(name, timeout=RPC_TIMEOUT)
