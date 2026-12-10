# 铁路图谱 RAG 管理系统

基于 Neo4j 的铁路知识图谱 RAG (Retrieval-Augmented Generation) 管理系统，提供知识图谱的数据管理、检索和问答功能。

## 项目结构

```
.
├── app.py                  # FastAPI 主应用，提供 RESTful API
├── railwaygraphrag.py      # 核心 RAG 类，封装图谱操作逻辑
├── models.py               # Pydantic 数据模型定义
├── utils.py                # 工具函数
├── log_config.py           # 日志配置
├── data_helper.py          # 数据导入导出辅助脚本
├── config/                 # 配置文件目录
│   ├── config_loader.py    # 配置加载器
│   ├── schema.py           # 配置项定义
│   └── relations_map.py    # 关系映射配置
├── Dockerfile              # 镜像构建文件
├── docker-compose.yaml     # 部署编排文件
├── requirements.txt        # Python 依赖
├── .env.example            # 环境变量模板
└── README.md
```

## 核心功能

### 1. 数据管理 API (app.py)

| 接口 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/export` | GET | 导出场景数据 |
| `/import-bulk` | POST | 批量导入数据 |
| `/ingest` | POST | 导入/更新单个 Case |
| `/scene/{scene_name}` | DELETE | 删除整个场景 |
| `/worker/{worker_id}` | DELETE | 删除工种关联并清理孤儿数据 |
| `/chunk/{chunk_id}` | DELETE | 按 chunk_id 删除并清理孤儿节点 |
| `/case` | DELETE | 删除指定 Case |
| `/worker/update` | PUT | 跨案例更新工种 ID |
| `/search` | POST | 检索接口 |
| `/search-detail` | POST | 详细检索接口 |
| `/chat` | POST | 问答接口 |

### 2. 数据导入导出 (data_helper.py)

```bash
# 导出场景数据
python data_helper.py export --scene <场景名> --output <输出文件.json>

# 示例：导出 chengduju 场景
python data_helper.py export --scene chengduju --output export_data.json

# 批量导入数据
python data_helper.py import --scene <场景名> --input <输入文件.json>

# 示例：导入到 chengduju_zhuanxiang 场景
python data_helper.py import --scene chengduju_zhuanxiang --input export_data.json

# 删除场景数据
python data_helper.py delete --scene <场景名>
```

## 数据格式

### Case 数据格式

```json
{
  "case_id": "2306",
  "name": "气体灭火系统储存容器内的灭火剂充装量和储存压力不符合要求。",
  "scene": "chengduju",
  "worker_ids": [156],
  "triples": [
    {
      "head": "气体灭火系统储存容器",
      "head_type": "EquipmentSystem",
      "relation": "violates",
      "tail": "灭火剂充装量和储存压力不符合要求",
      "tail_type": "EquipmentFault",
      "chunk_ids": [2003661358559580168]
    }
  ]
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| case_id | string | 案例唯一标识 |
| name | string | 案例名称/描述 |
| scene | string | 场景名称 |
| worker_ids | array[int] | 关联工种ID列表 |
| triples | array[object] | 知识三元组列表 |
| triples[].head | string | 头实体 |
| triples[].head_type | string | 头实体类型 |
| triples[].relation | string | 关系 |
| triples[].tail | string | 尾实体 |
| triples[].tail_type | string | 尾实体类型 |
| triples[].chunk_ids | array[int] | 关联文档块ID |

## 启动服务

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务
python app.py

# 或使用 uvicorn
uvicorn app:app --host 0.0.0.0 --port 8007 --reload
```

## Docker 部署

```bash
# 1. 准备环境变量（按目标环境修改 Neo4j 与 Embedding 服务地址、账号密码）
cp .env.example .env

# 2. 构建并启动
docker compose up -d --build

# 3. 健康检查（端口与 .env 中的 APP_PORT 一致）
curl http://localhost:8007/health
```

`docker-compose.yaml` 的宿主机端口和容器端口都读取 `.env` 中的 `APP_PORT`，修改后执行 `docker compose down && docker compose up -d --build` 即可生效；可用 `docker compose config` 确认最终端口映射。

## 离线部署（生产环境）

在有网络的构建机上构建并导出镜像：

```bash
docker compose up -d --build
mkdir -p dist
docker save graph-rag-railway-graph-rag:latest | gzip > dist/railway-graph-rag.tar.gz
```

离线服务器上加载并启动：

```bash
gunzip -c dist/railway-graph-rag.tar.gz | docker load
cp .env.example .env      # 按实际环境修改 Neo4j / Embedding 地址和端口
docker compose up -d      # 本地已有镜像，不会重新构建
```

镜像名由 `.env` 的 `IMAGE_NAME` 决定，默认 `graph-rag-railway-graph-rag:latest`。如果加载后的 tag 与它不一致，把 `IMAGE_NAME` 改成实际 tag，或执行 `docker tag <实际tag> graph-rag-railway-graph-rag:latest`。

注意：配置了 `build` 时，只有本地不存在对应镜像才会构建；代码有更新需要重新构建时请加 `--build`。

### 多架构离线包（x86 / ARM 自适应）

单个镜像 tag 无法自动选择架构，离线环境也不支持多架构 manifest。使用脚本打一个包含两种架构的包，部署时按宿主机架构自动选择：

构建机（交叉构建需已安装 QEMU binfmt）：

```bash
bash build-images.sh
# 产出 dist/railway-graph-rag-images.tar.gz，内含 amd64 与 arm64 两个镜像
```

任意架构的服务器上：

```bash
bash deploy.sh railway-graph-rag-images.tar.gz
# 脚本自动识别 uname -m，选择 amd64/arm64 镜像后启动服务
```

如果镜像已经在本机，直接 `bash deploy.sh` 即可。

## 配置说明

配置文件位于 `config/` 目录，支持以下配置项：

- **Neo4j 连接**: 图数据库连接信息
- **模型配置**: Embedding 模型服务地址和参数
- **检索配置**: 默认场景、初始化 Schema 等

服务启动时会自动检查 Neo4j 的约束与索引，缺失时自动初始化，已存在则跳过；如需强制重建，将 `.env` 中的 `INIT_SCHEMA` 设为 `true`。

## 使用示例

### 1. 导出数据

```bash
python data_helper.py export --scene chengduju_2003661356189798401 --output export_data.json
```

### 2. 导入到新场景

```bash
# 使用 data_helper.py 导入到指定场景
python data_helper.py import --scene chengduju_zhuanxiang --input export_data.json
```

### 3. API 调用示例

```bash
# 健康检查
curl http://192.168.1.234:8007/health

# 导出数据
curl "http://192.168.1.234:8007/export?scene=chengduju"

# 批量导入
curl -X POST "http://192.168.1.234:8007/import-bulk?scene=chengduju" \
  -H "Content-Type: application/json" \
  -d @export_data.json
```

## 注意事项

1. **数据清理**: 导入时会自动清理无效三元组（head 或 tail 为空的）
2. **worker_ids**: 如果为空会自动填充默认值 `[1]`
3. **批量导入**: 大数据量建议分批调用 `/import-bulk` 接口，避免单次请求超时
4. **场景隔离**: 不同场景的数据相互隔离，删除场景不会影响其他场景

## 依赖

- Python 3.8+
- Neo4j 4.x/5.x
- FastAPI
- Pydantic
- Requests
