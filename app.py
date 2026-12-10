import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, Path
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from typing import List, Optional, Dict, Any
from config.config_loader import configs
from railwaygraphrag import RailwayGraphRAG
from log_config import logger
from models import (
    IngestCase,
    UpdateWorkerRequest,
    SearchRequest,
    UpdateCaseRequest,
    DeleteCaseRequest,
)
from utils import check_triples_relations


app = FastAPI(title="铁路图谱 RAG 管理服务")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    error_messages = []
    for error in errors:
        field = ".".join(str(loc) for loc in error["loc"])
        msg = error["msg"]
        error_messages.append(f"{field}: {msg}")
    
    error_message = "; ".join(error_messages)
    logger.warning(f"参数校验失败: {error_message}")
    
    return JSONResponse(
        status_code=422,
        content={
            "code": 422,
            "data": None,
            "message": f"参数校验失败: {error_message}"
        }
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.warning(f"HTTP异常: {exc.detail}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.status_code,
            "data": None,
            "message": str(exc.detail)
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"未捕获的异常: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "code": 500,
            "data": None,
            "message": "服务器内部错误"
        }
    )

# --- 配置区域 ---
NEO4J_URI = configs["graph"].uri
NEO4J_AUTH = (configs["graph"].user, configs["graph"].password)

# 初始化全局 RAG 实例
rag = RailwayGraphRAG(NEO4J_URI, NEO4J_AUTH)


@app.on_event("startup")
def init_graph_schema():
    """启动时自动检查图谱索引/约束，缺失则初始化，已存在则跳过"""
    try:
        rag.ensure_schema()
    except Exception:
        logger.error("自动初始化图谱 Schema 失败，请检查 Neo4j 连接配置", exc_info=True)


# --- 工具函数 ---

def success_response(data: Any = None, message: str = "操作成功") -> Dict[str, Any]:
    return {
        "code": 200,
        "data": data,
        "message": message
    }


def error_response(message: str = "操作失败", code: int = 500) -> Dict[str, Any]:
    return {
        "code": code,
        "data": None,
        "message": message
    }


def prepare_triples(triples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return check_triples_relations(triples)


def format_ingest_data(data: IngestCase) -> Dict[str, Any]:
    formatted = data.model_dump()
    formatted["triples"] = prepare_triples(formatted["triples"])
    return formatted


# --- API 接口 ---

@app.get("/health", summary="健康检查")
async def health_check() -> Dict[str, Any]:
    return success_response(
        data={"status": "healthy", "service": "railway-graph-rag"},
        message="服务健康"
    )

@app.delete("/scene/{scene_name}", summary="1. 删除整个场景所有数据")
async def delete_scene(
    scene_name: str = Path(..., min_length=1, description="场景名称")
) -> Dict[str, Any]:
    scene_name = scene_name.strip()
    rag.delete_data_by_scene(scene=scene_name)
    logger.info(f"场景 {scene_name} 已清空")
    return success_response(message=f"场景 {scene_name} 已清空")


@app.delete("/worker/{worker_id}", summary="2. 删除工种关联并清理孤儿数据")
async def delete_worker(
    worker_id: int = Path(..., gt=0, description="工种ID"),
    scene: str = Query(default="chengduju", min_length=1, description="场景名称")
) -> Dict[str, Any]:
    scene = scene.strip()
    rag.delete_worker_id_and_cleanup(worker_id, scene)
    logger.info(f"工种 ID {worker_id} 在场景 {scene} 中的相关引用已清理")
    return success_response(message=f"工种 ID {worker_id} 相关引用已清理")


@app.delete("/chunk/{chunk_id}", summary="3. 按 chunk_id 删除并清理孤儿节点")
async def delete_chunk(
    chunk_id: int = Path(..., gt=0, description="Chunk ID")
) -> Dict[str, Any]:
    rag.delete_by_chunk_id(chunk_id)
    logger.info(f"Chunk {chunk_id} 相关数据已清理")
    return success_response(message=f"Chunk {chunk_id} 相关数据已清理")


@app.delete("/case", summary="3.5. 删除指定Case及其关联数据")
async def delete_case(data: DeleteCaseRequest) -> Dict[str, Any]:
    success = rag.delete_case_and_cleanup(scene=data.scene, case_id=data.case_id)
    if success:
        return success_response(
            data={"case_id": data.case_id, "scene": data.scene},
            message=f"Case {data.case_id} 已删除"
        )
    else:
        return error_response(message=f"Case {data.case_id} 未找到或删除失败", code=404)


@app.post("/ingest", summary="4. 导入/更新单个 Case 数据")
async def ingest_case(data: IngestCase) -> Dict[str, Any]:
    formatted_data = [format_ingest_data(data)]
    total = len(data.triples)
    kept = len(formatted_data[0]["triples"])

    if total > 0 and kept == 0:
        logger.error(
            f"Case {data.case_id} (场景 {data.scene}) 的 {total} 条三元组全部被过滤，"
            f"本次只会写入 Case 节点，不会产生实体和关系，请检查实体类型/关系是否在白名单中"
        )

    # 使用异步导入，显著提高性能
    await rag.ingest_data_async(formatted_data, scene=data.scene)
    logger.info(f"Case {data.case_id} 数据导入成功，三元组 {kept}/{total} 条")
    return success_response(
        data={"case_id": data.case_id},
        message=f"Case {data.case_id} 数据导入成功"
    )


@app.get("/export", summary="5. 导出数据接口")
async def export_data(
    scene: str = Query(..., min_length=1, description="场景名称"),
    worker_id: Optional[int] = Query(None, gt=0, description="可选：按工种ID过滤")
) -> Dict[str, Any]:
    scene = scene.strip()
    data = rag.export_scene_data(scene, worker_id)
    logger.info(f"导出场景 {scene} 数据，数量: {len(data)}")
    return success_response(
        data={"all_datas": data, "count": len(data)},
        message=f"导出场景 {scene} 数据成功"
    )


@app.post("/import-bulk", summary="6. 批量导入接口")
async def import_bulk(data: List[IngestCase], scene: str = "default") -> Dict[str, Any]:
    formatted_list = [format_ingest_data(item) for item in data]
    total = sum(len(item.triples) for item in data)
    kept = sum(len(item["triples"]) for item in formatted_list)

    if total > 0 and kept == 0:
        logger.error(
            f"批量导入场景 {scene} 的 {total} 条三元组全部被过滤，"
            f"本次只会写入 {len(formatted_list)} 个 Case 节点，不会产生实体和关系，"
            f"请检查实体类型/关系是否在白名单中"
        )

    # 使用异步导入，显著提高性能
    await rag.ingest_data_async(formatted_list, scene=scene)
    logger.info(f"批量导入场景 {scene} 数据，{len(formatted_list)} 个 Case，三元组 {kept}/{total} 条")
    return success_response(
        data={"imported_count": len(formatted_list)},
        message=f"批量导入场景 {scene} 数据成功"
    )


@app.put("/worker/update", summary="7. 跨案例更新工种 ID")
async def update_worker_id(data: UpdateWorkerRequest) -> Dict[str, Any]:
    updated_count = rag.update_worker_id_by_scene(data.old_id, data.new_id, data.scene)
    logger.info(f"工种 ID 从 {data.old_id} 更新为 {data.new_id}，影响案例数: {updated_count}")
    if updated_count > 0:
        return success_response(
            data={"old_id": data.old_id, "new_id": data.new_id, "updated_count": updated_count},
            message=f"工种 ID 已更新。受影响的案例数量: {updated_count}"
        )
    else:
        return error_response(message="未找到需要更新的案例")


@app.post("/search", summary="8. 混合图谱向量检索")
async def search_graph_rag(data: SearchRequest) -> Dict[str, Any]:
    triples_dicts = [t.model_dump() for t in data.extracted_triples]
    triples_dicts = prepare_triples(triples_dicts)
    
    results = rag.hybrid_search_with_voting(
        query_text=data.query_text,
        extracted_triples=triples_dicts,
        top_k=data.top_k,
        scene=data.scene,
        worker_id=data.worker_id
    )
    
    logger.info(f"搜索完成，查询: {data.query_text}，结果数: {len(results) if results else 0}")
    return success_response(
        data={"query": data.query_text, "results": results},
        message=f"搜索完成，共找到 {len(results) if results else 0} 条结果"
    )


@app.put("/case/update", summary="9. 更新Case名称和工种IDs")
async def update_case(data: UpdateCaseRequest) -> Dict[str, Any]:
    updated_count = rag.update_worker_id_and_case_name(
        scene=data.scene,
        case_id=data.case_id,
        case_name=data.case_name,
        worker_ids=data.worker_ids
    )
    logger.info(f"Case {data.case_id} 更新完成：名称 -> {data.case_name}, 工种 -> {data.worker_ids}")
    if updated_count > 0:
        return success_response(
            data={"case_id": data.case_id, "case_name": data.case_name, "worker_ids": data.worker_ids, "updated_count": updated_count},
            message=f"Case {data.case_id} 更新完成"
        )
    else:
        return error_response(message=f"Case {data.case_id} 更新失败，未找到对应数据")

# 启动命令：uvicorn script_name:app --host 0.0.0.0 --port 8000
if __name__ == "__main__":
    uvicorn.run(app, host=configs["app"].host, port=configs["app"].port)