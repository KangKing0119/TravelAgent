# TravelAgent · 远行

按**目的地、出发日期、人数和团队总预算**规划一次单城市旅行。比如，两个人带 5,000 元去杭州玩三天，先看看每天去哪里、预计花多少，再说一句「把第二天下午改成室内活动，酒店保留」。可以对比修改前后的行程，把满意的版本存到「我的行程」，或导出为中文 PDF。

[本地环境部署](#本地环境部署) · [生产环境部署](#生产环境部署) · [可选配置](#可选配置) · [测试与排障](#测试与排障)

![远行首页封面素材，新疆那拉提草原](frontend/public/images/nalati.webp)

## 项目功能

- **生成行程**　支持 1–14 天、1–16 人。按出行偏好安排景点、用餐与住宿，列出每日小计、总费用和攻略来源。预算单位为人民币，费用为估算值。
- **查找目的地**　支持中文、拼音和首字母搜索。内置 49 城攻略，配置高德后还可按需查询其他城市的景点、近期天气和地图导航。
- **调整行程**　生成时实时显示进度，之后可按日期、时段或预算提出修改。保留不同版本，便于回看和导出。

**不填 API Key 也能体验内置城市。** 默认使用本地攻略与改程规则，百炼用于增强自然语言理解，高德用于联网查询。城市联想列表比内置攻略库更大，能搜到的城市未必已有足够的景点数据。

| 目录 | 技术 | 职责 |
| --- | --- | --- |
| [frontend](frontend/) | Vue 3、TypeScript、Vite | 旅行表单、行程预览、地图和历史版本 |
| [backend](backend/) | Java 21、Spring Boot、JDBC、PDFBox | 提交任务、推送进度、保存版本和导出 PDF |
| [agent](agent/) | Python、FastAPI、LangGraph、Milvus | 检索攻略、编排行程、解析改程意图和保存会话 |

浏览器统一通过 `/api` 访问后端。开发时由 Vite 转发请求，生产时由 Nginx 转发。Spring Boot 通过内部 HTTP 调用 Agent。

## 本地环境部署

### 1. 获取代码

安装 Git。克隆私有仓库时，请使用有读取权限的 GitHub 账号。已有源码可直接进入项目根目录。

```bash
git clone https://github.com/KangKing0119/TravelAgent.git
cd TravelAgent
```

首次运行从 [环境变量模板](.env.example) 创建本地配置。已有 `.env` 时保留原文件。仅在本机的 `.env` 中填写真实凭据，勿写进模板或提交到 Git。

```powershell
# Windows PowerShell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

```bash
# macOS / Linux
if [ ! -f .env ]; then cp .env.example .env; fi
```

### 2. 分别启动三个服务

准备 **JDK 21、Maven 3.9、[uv](https://docs.astral.sh/uv/getting-started/installation/)、Node.js 22.12+ 和 npm**。下面用 uv 管理 Python 3.12。只想通过 Docker 体验时可跳到本节末尾。

在项目根目录打开三个终端，按顺序执行并保持运行。Windows PowerShell 如果阻止运行 `npm.ps1`，将以下命令中的 `npm` 换成 `npm.cmd`。

**终端一 · Agent**

```bash
cd agent
uv sync --locked --python 3.12
uv run --locked python travel_agent/main.py
```

打开 [Agent 健康检查](http://127.0.0.1:8000/health)。本地默认使用 SQLite 和 Milvus Lite，首次检索时同步攻略，无需手动导入数据。

**终端二 · 后端**

```bash
cd backend
mvn -v
mvn spring-boot:run
```

检查 `mvn -v` 显示的 Java 版本为 21。Spring Boot 会在 `backend/data/` 创建 H2 文件，并执行 [schema.sql](backend/src/main/resources/schema.sql) 初始化表结构。通过 [后端健康检查](http://127.0.0.1:8080/api/health) 确认服务已启动。

**终端三 · 前端**

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

### 3. 验证本地部署

1. 访问 [目的地接口](http://127.0.0.1:5173/api/destinations)，确认返回包含 49 座城市的 `destinations` 列表。这一步同时检查 Vite 代理、后端与 Agent 的通信。若 5173 已占用，请按 Vite 打印的端口访问。
2. 打开 [远行首页](http://127.0.0.1:5173)，用上面的杭州示例生成行程，修改第二天下午的安排，保存新版本，再导出 PDF。
3. 用完后在各终端按 `Ctrl+C` 停止服务。本地数据库保存在 `backend/data/` 和 `agent/.data/`，下次启动可继续使用。

<details>
<summary>可选方式 · 用 Docker 一次启动完整应用</summary>

安装支持 Linux 容器的 Docker 和 Compose 2.24.4 或更高版本。先停止占用 8080 的本地后端，在项目根目录执行以下命令。单独使用 `compose.yaml` 只会启动基础设施。

```bash
docker compose -f compose.yaml -f compose.ubuntu.yaml config --quiet
docker compose -f compose.yaml -f compose.ubuntu.yaml up -d --build --wait
docker compose -f compose.yaml -f compose.ubuntu.yaml ps
```

访问 [应用首页](http://127.0.0.1:8080) 和 [目的地接口](http://127.0.0.1:8080/api/destinations)。此时用的是 Docker 命名卷，和源码模式的本地数据相互独立。停止时执行 `docker compose -f compose.yaml -f compose.ubuntu.yaml down`。

</details>

## 生产环境部署

以下步骤适用于**单台 Ubuntu 服务器**。使用 [基础配置](compose.yaml) 和 [应用配置](compose.ubuntu.yaml) 启动 Nginx、后端、Agent、Milvus、etcd 和 MinIO。默认仅发布服务器本机的 `127.0.0.1:8080`。应用没有按用户隔离行程历史，适合个人或互相信任的小组。

### 1. 准备服务器

建议从 4 核 CPU、16 GB 内存和 SSD 起步，按实际负载调整。先安装 [Docker Engine 和 Compose 插件](https://docs.docker.com/engine/install/ubuntu/)。应用运行时由镜像提供，服务器无需另装 Java、Python 和 Node.js。

```bash
sudo apt-get update
sudo apt-get install -y git curl openssl nano
sudo docker version
sudo docker compose version
```

确认 Docker 服务可用，Compose **至少为 2.24.4**，以支持 [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value)。私有仓库请先为部署账号准备读取权限。下面的 HTTPS 命令可配合 Git 凭据管理器使用，避免把令牌拼进 URL。若已配置只读 SSH 部署密钥，可改用 `git@github.com:KangKing0119/TravelAgent.git` 克隆。

```bash
git clone https://github.com/KangKing0119/TravelAgent.git
cd TravelAgent
```

### 2. 创建独立的生产配置

首次部署在服务器项目根目录执行。以下命令只在 `.env` 不存在时生成 MinIO 的独立账号和密码，已有配置不会被覆盖。

```bash
if [ ! -e .env ]; then
  install -m 600 .env.example .env
  sed -i "s/^TRAVEL_MINIO_USER=.*/TRAVEL_MINIO_USER=travel$(openssl rand -hex 6)/" .env
  sed -i "s/^TRAVEL_MINIO_PASSWORD=.*/TRAVEL_MINIO_PASSWORD=$(openssl rand -hex 24)/" .env
fi
chmod 600 .env
nano .env
```

- 核对 `TRAVEL_MINIO_USER` 和 `TRAVEL_MINIO_PASSWORD` 均有值。保管好生产配置，已有部署应沿用原存储凭据。
- 保留默认的 `TRAVEL_WEB_BIND=127.0.0.1`。若 8080 已占用，取消 `TRAVEL_WEB_PORT` 的注释并指定空闲端口，同步修改下文访问地址。
- 需要在线服务时填写[可选配置](#可选配置)。容器内 Agent 自动连接 `http://milvus:19530`，无需填写本机的 `MILVUS_URI`。
- 默认使用 H2 和 SQLite。若计划从第一天就使用 PostgreSQL，先完成下文的 [PostgreSQL 配置](#postgresql)，再启动其余服务。

### 3. 构建并启动

以下命令均在项目根目录执行。先定义一个仅在当前 Bash 终端有效的函数，保持两份配置的合并顺序。重新登录服务器后需要再次定义。

```bash
travel_compose() {
  sudo docker compose -f compose.yaml -f compose.ubuntu.yaml "$@"
}

travel_compose config --quiet
travel_compose up -d --build --wait
travel_compose ps -a
```

首次构建需要下载镜像、系统包、Maven、Python 和 npm 依赖。镜像拉取受限时参阅[镜像代理与离线导入](docs/images.md)。`milvus-volume-init` 是一次性初始化任务，正常完成后显示 `Exited (0)`。

### 4. 验收与访问

在服务器上依次检查 Nginx、Java 后端和 Agent。预期分别得到 `ok`、含 `"status":"ok"` 的响应以及城市列表。

```bash
curl -fsS http://127.0.0.1:8080/healthz
curl -fsS http://127.0.0.1:8080/api/health
curl -fsS http://127.0.0.1:8080/api/destinations
```

**个人访问**可以在自己的电脑上建立 SSH 隧道。将 `user@server` 替换为真实 SSH 用户和服务器地址，保持终端开启。

```bash
ssh -N -L 18080:127.0.0.1:8080 user@server
```

打开 [http://127.0.0.1:18080](http://127.0.0.1:18080)，生成一次行程并验证保存和 PDF 导出。城市列表只验证服务间通信，生成行程才能覆盖检索和数据库写入。

**团队访问**应通过已有的 HTTPS 网关对整个站点实施身份认证，包含所有 `/api` 路径。下面是同机 Nginx 的转发片段，放入已配置证书和访问认证的 `server` 块中。关闭响应缓冲后，浏览器可以实时收到 SSE 进度。不要直接向公网开放无认证的应用或数据库端口。

```nginx
location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection "";
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;
    proxy_read_timeout 240s;
}
```

### 5. 日志、更新与备份

```bash
travel_compose logs --tail=100 frontend backend agent milvus
# 备份后拉取更新。只修改 .env 时可跳过 git pull
git pull --ff-only
travel_compose config --quiet
travel_compose up -d --build --wait
travel_compose ps
```

更新后重复上面的验收步骤。临时停机用 `travel_compose stop`，恢复用 `travel_compose start`。卸下容器可用 `travel_compose down`。**加上 `-v` 会删除命名卷及其中的数据。**

| 数据 | Compose 卷名（逻辑名） |
| --- | --- |
| H2 行程和历史版本 | `travel_backend_data` |
| SQLite 会话检查点 | `travel_agent_data` |
| Milvus 数据、元数据与对象存储 | `travel_milvus`、`travel_milvus_etcd`、`travel_milvus_minio` |
| 可选 PostgreSQL | `travel_postgres` |

升级前记录 `git rev-parse HEAD`，单独加密保管 `.env`。默认文件数据库建议停机后对相关卷做一致性快照，在独立环境验证可恢复性。使用 PostgreSQL 时另做数据库备份。克隆源码不会迁移开发机上的行程和会话。

## 可选配置

### 模型、地图与向量检索

| 变量 | 作用 |
| --- | --- |
| `BAILIAN_BASE_URL`、`BAILIAN_API_KEY`、`BAILIAN_MODEL` | 一起填写百炼业务空间的 OpenAI 兼容地址、密钥和已开通的模型名。未配置时使用本地改程规则。[接入说明](https://help.aliyun.com/zh/model-studio/deepseek-api) |
| `AMAP_MCP_KEY` | [高德 Web 服务 Key](https://lbs.amap.com/api/mcp-server/gettingstarted)，用于查询景点详情、补充目的地和近期天气。实际预报范围取决于服务返回结果。 |
| `MILVUS_URI`、`MILVUS_TOKEN` | 源码模式连接独立向量库时使用。留空默认使用 `agent/.data/guide-vectors.db`。 |
| `MILVUS_COLLECTION` | 内置攻略集合，默认 `travel_guide_embeddings_v1`。地图补充的景点存入 `travel_city_places_v1`。 |

源码模式下 Agent 读取项目根目录的 `.env`，修改上述配置后请重启 Agent。完整 Compose 部署修改后重新运行 `travel_compose up -d --build --wait`。启用第三方服务后，相关改程文本或查询条件会发送到对应服务。

只想让本机 Agent 连接独立 Milvus 时，从根目录执行 `docker compose up -d --wait milvus`，在 `.env` 中设置 `MILVUS_URI=http://127.0.0.1:19530`，然后重启 Agent。向量库暂不可用时，内置攻略可回退到内存检索。

本地 MCP 客户端可通过 Streamable HTTP 连接 `http://127.0.0.1:8000/mcp`，使用 `travel_attractions`、`travel_weather` 和 `travel_map`。生产容器内地址为 `http://agent:8000/mcp`，默认不对外发布。

### PostgreSQL

**完整 Compose 部署**可将行程和检查点存入 PostgreSQL。首次启动前，在服务器 `.env` 中取消模板里五行 PostgreSQL 配置的注释，用 `openssl rand -hex 24` 生成随机值填入 `TRAVEL_DB_PASSWORD`。保留模板中的 `${TRAVEL_DB_PASSWORD}` 引用，两个应用会使用同一密码。先按生产部署第 3 步定义 `travel_compose`，然后执行以下命令，等待数据库就绪后再启动应用。

```bash
travel_compose --profile postgres config --quiet
travel_compose --profile postgres up -d --wait postgres
travel_compose --profile postgres up -d --build --wait
```

此后部署、查看状态和停机都加上 `--profile postgres`。数据库主机名使用 `postgres`。更改已初始化的数据库密码还需在数据库内同步修改，切换数据库不会自动迁移原来的 H2 或 SQLite 数据。

**本机源码部署**可从根目录执行 `docker compose --profile postgres up -d --wait postgres`。提前设置 `TRAVEL_DB_PASSWORD`，并在对应服务的启动终端导出下列进程环境变量。将示例中的 `YOUR_PASSWORD` 替换为该密码，建议使用随机十六进制字符串。

| 进程 | 环境变量 | 本机示例 |
| --- | --- | --- |
| Spring Boot | `SPRING_DATASOURCE_URL` | `jdbc:postgresql://127.0.0.1:5432/travel` |
| Spring Boot | `SPRING_DATASOURCE_USERNAME` | `travel` |
| Spring Boot | `SPRING_DATASOURCE_PASSWORD` | `YOUR_PASSWORD` |
| Agent | `CHECKPOINT_POSTGRES_DSN` | `postgresql://travel:YOUR_PASSWORD@127.0.0.1:5432/travel` |

源码启动时仅把这四个变量写入根目录 `.env` 不会生效。请在 PowerShell 使用 `$env:变量名 = '值'`，在 Bash 使用 `export 变量名='值'`，或在 IDE 运行配置中设置。

## 测试与排障

完成本地依赖安装后，在对应目录执行以下命令。

| 目录 | 命令 | 检查内容 |
| --- | --- | --- |
| `agent/` | `uv run --locked python -m pytest -q` | 攻略检索、排期、预算、局部修改、会话恢复和 MCP |
| `backend/` | `mvn package` | 编译和 Spring Boot 打包 |
| `frontend/` | `npm test` 和 `npm run build` | 城市搜索、类型检查和生产构建 |

| 现象 | 排查建议 |
| --- | --- |
| 后端正常，目的地接口返回 503 | 检查 Agent 的 `/health` 与后端进程的 `TRAVEL_AGENT_URL`。源码模式默认 `http://127.0.0.1:8000`，容器内使用 `http://agent:8000`。 |
| 开发页面无法调用后端 | 检查 8080 是否被占用。如已调整后端端口，同步修改 Vite 进程的 `VITE_API_PROXY` 并重启。 |
| 进度只在最后一次性出现 | 检查外层代理是否开启了响应缓冲，确认 SSE 连接的读取超时足够长。 |
| 导出 PDF 提示缺少字体 | 给后端进程设置 `TRAVEL_PDF_FONT`，指向可读的中文 TTF 或 TTC 文件。后端镜像已安装文泉驿字体。 |
| 容器健康检查失败 | 先看 `travel_compose ps -a`，再查对应服务日志。Milvus 依赖 etcd、MinIO 和卷初始化任务，首次启动可能较慢。 |

[城市索引、字体许可和封面素材](docs/assets.md) · [镜像代理与离线部署](docs/images.md)
