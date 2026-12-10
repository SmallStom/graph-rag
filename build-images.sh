#!/usr/bin/env bash
# 构建 amd64 / arm64 双架构镜像并导出为一个离线包
# 用法: bash build-images.sh
set -euo pipefail

IMAGE_BASE="${IMAGE_BASE:-graph-rag-railway-graph-rag}"
DIST_DIR="${DIST_DIR:-dist}"
OUTPUT="${OUTPUT:-${DIST_DIR}/${IMAGE_BASE}-images.tar.gz}"

mkdir -p "${DIST_DIR}"

echo ">>> 构建 ${IMAGE_BASE}:amd64"
docker buildx build --platform linux/amd64 -t "${IMAGE_BASE}:amd64" --load .

echo ">>> 构建 ${IMAGE_BASE}:arm64"
docker buildx build --platform linux/arm64 -t "${IMAGE_BASE}:arm64" --load .

echo ">>> 导出到 ${OUTPUT}"
docker save "${IMAGE_BASE}:amd64" "${IMAGE_BASE}:arm64" | gzip > "${OUTPUT}"

echo "完成: ${OUTPUT}"
