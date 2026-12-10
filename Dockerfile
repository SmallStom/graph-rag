FROM python:3.12-slim-bookworm AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_PORT=8007

COPY --from=builder /install /usr/local

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 只复制运行必需文件，避免把离线镜像包、日志、数据等打进镜像
COPY app.py railwaygraphrag.py models.py utils.py log_config.py data_helper.py requirements.txt ./
COPY config ./config

EXPOSE 8007

CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${APP_PORT}"]
