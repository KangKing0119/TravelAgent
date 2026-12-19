# Ubuntu 镜像下载与离线导入

中国大陆的 Ubuntu 服务器可以按需通过 DaoCloud 镜像站拉取本项目的 Docker Hub、Quay 和 GHCR 镜像。在已有的 `.env` 中设置下面这项，并检查是否设置过优先级更高的 `TRAVEL_DOCKERHUB_PREFIX`。 [DaoCloud 镜像站说明](https://docs.daocloud.io/tf/community/mirror/)

```dotenv
TRAVEL_REGISTRY_PREFIX=m.daocloud.io/
```

在服务器的项目目录先拉取数据库镜像，再构建并启动应用。

```bash
sudo docker compose -f compose.yaml -f compose.ubuntu.yaml pull milvus minio etcd
sudo docker compose -f compose.yaml -f compose.ubuntu.yaml up -d --build --wait
```

公共镜像站有缓存和限流规则，实际速度取决于服务器到镜像站的线路。两项均留空时使用上游镜像仓库。`TRAVEL_DOCKERHUB_PREFIX` 可单独指定 Docker Hub 缓存。 [缓存与限流说明](https://github.com/DaoCloud/public-image-mirror/issues/2328)

如果服务器也无法访问缓存，可以通过已有 HTTPS 代理为 Docker daemon 配置出站连接，或在能访问镜像仓库的同架构 Docker 主机上预构建整套镜像。配置代理时，将设置合并到服务器现有的 Docker daemon 配置。 [Docker daemon 代理配置](https://docs.docker.com/engine/daemon/proxy/)

离线导入时，先在构建机的项目根目录打包镜像。

```bash
sudo docker compose -f compose.yaml -f compose.ubuntu.yaml pull --ignore-buildable
sudo docker compose -f compose.yaml -f compose.ubuntu.yaml build
images=$(sudo docker compose -f compose.yaml -f compose.ubuntu.yaml config --images | sort -u)
sudo docker image save -o ../travel-planner-images.tar $images
```

把镜像包上传到 Ubuntu 项目目录的上一级。确保两台机器使用相同的镜像源配置，然后在 Ubuntu 的项目根目录执行以下命令。

```bash
sudo docker image load -i ../travel-planner-images.tar
sudo docker compose -f compose.yaml -f compose.ubuntu.yaml up -d --no-build --pull never --wait
```
