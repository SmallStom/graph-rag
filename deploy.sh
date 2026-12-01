#!/usr/bin/env bash
# 按当前宿主机架构选择对应镜像并启动服务
# 用法:
#   bash deploy.sh                          # 镜像已在本机时直接启动
#   bash deploy.sh railway-graph-rag-images.tar.gz   # 先加载离线包再启动
set -euo pipefail

IMAGE_BASE="${IMAGE_BASE:-graph-rag-railway-graph-rag}"
ARCHIVE="${1:-}"

if [ -n "${ARCHIVE}" ]; then
    echo ">>> 加载镜像包 ${ARCHIVE}"
    gunzip -c "${ARCHIVE}" | docker load
fi

case "$(uname -m)" in
    x86_64 | amd64) SUFFIX=amd64 ;;
    aarch64 | arm64) SUFFIX=arm64 ;;
    *)
        echo "不支持的架构: $(uname -m)" >&2
        exit 1
        ;;
esac

if ! docker image inspect "${IMAGE_BASE}:${SUFFIX}" >/dev/null 2>&1; then
    echo "未找到 ${IMAGE_BASE}:${SUFFIX}，请先加载对应的离线镜像包" >&2
    exit 1
fi

echo ">>> 当前架构 $(uname -m)，使用 ${IMAGE_BASE}:${SUFFIX}"
docker tag "${IMAGE_BASE}:${SUFFIX}" "${IMAGE_BASE}:latest"
export IMAGE_NAME="${IMAGE_BASE}:latest"

docker compose up -d
docker compose ps
