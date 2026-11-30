"""
批量测试 search_graph_rag 接口脚本
使用 FastAPI TestClient 并行发送请求
"""
import json
import ast
import time
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
from fastapi.testclient import TestClient
from app import app
from log_config import logger
from expand_topk import chat_with_dify_block_graph


def process_single_query(client, query, triples, top_k, scene, worker_id):
    """
    处理单个查询请求
    
    Args:
        client: FastAPI TestClient 实例
        query: 查询文本
        triples: 三元组列表
        top_k: 返回结果数量
        scene: 场景名称
        worker_id: 工种ID过滤
    
    Returns:
        dict: 查询结果
    """
    try:
        search_data = {
            "query_text": query,
            "extracted_triples": triples if triples else [],
            "top_k": top_k,
            "scene": scene,
            "worker_id": worker_id
        }
        
        response = client.post("/search", json=search_data)
        
        if response.status_code == 200:
            result = response.json()
            if result["status"] == "success" and "data" in result:
                data = result["data"]
                if len(data) < 2:
                    return {
                        "success": True,
                        "case_id_1": data[0]["case_id"] if data else None,
                        "case_id_2": None,
                        "results": data,
                        "top_2_case_id": 0
                    }
                else:
                    return {
                        "success": True,
                        "case_id_1": data[0]["case_id"],
                        "case_id_2": data[1]["case_id"],
                        "results": data,
                        "top_2_case_id": data[1]["case_id"]
                    }
            else:
                return {
                    "success": False,
                    "error": f"API返回失败: {result}",
                    "case_id_1": None,
                    "case_id_2": None,
                    "results": [],
                    "top_2_case_id": 0
                }
        else:
            return {
                "success": False,
                "error": f"HTTP错误: {response.status_code}",
                "case_id_1": None,
                "case_id_2": None,
                "results": [],
                "top_2_case_id": 0
            }
    
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "case_id_1": None,
            "case_id_2": None,
            "results": [],
            "top_2_case_id": 0
        }


def batch_test_with_parallel(
    input_file: str,
    output_file: str,
    query_column: int = 4,
    triples_column: int = 7,
    scene: str = "成都局",
    worker_id: int = 123,
    top_k: int = 5,
    max_workers: int = 10
):
    """
    批量测试接口（并行版本）
    
    Args:
        input_file: 输入Excel文件路径
        output_file: 输出Excel文件路径
        query_column: 查询文本所在列索引
        triples_column: 三元组所在列索引
        scene: 场景名称
        worker_id: 工种ID
        top_k: 返回结果数量
        max_workers: 最大并行线程数
    """
    logger.info(f"读取测试数据: {input_file}")
    datas = pd.read_excel(input_file)
    
    logger.info(f"数据行数: {len(datas)}")
    logger.info(f"开始批量测试，使用 {max_workers} 个并行线程...")
    
    results = {}
    
    with TestClient(app) as client:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures_map = {}
            
            for idx, line in enumerate(datas.loc[:, :].values):
                query = line[query_column]
                try:
                    triples_str = str(line[triples_column])
                    if pd.isna(triples_str) or triples_str == 'nan':
                        triples = []
                    else:
                        triples = ast.literal_eval(triples_str)
                except Exception as e:
                    logger.warning(f"第 {idx+1} 行解析三元组失败: {e}")
                    triples = []
                
                future = executor.submit(
                    process_single_query,
                    client,
                    query,
                    triples,
                    top_k,
                    scene,
                    worker_id
                )
                futures_map[future] = idx
            
            for future in tqdm(as_completed(futures_map.keys()), total=len(futures_map), desc="测试进度"):
                idx = futures_map[future]
                result = future.result()
                results[idx] = result
    
    logger.info("整理测试结果...")
    test_results = []
    for idx in range(len(datas)):
        if idx in results:
            result = results[idx]
            test_results.append(result)
        else:
            test_results.append({
                "success": False,
                "error": "索引越界",
                "case_id_1": None,
                "case_id_2": None,
                "results": [],
                "top_2_case_id": 0
            })
    
    datas["图谱召回case_id"] = [r["case_id_1"] for r in test_results]
    datas["图谱召回top_2"] = [json.dumps(r["results"], ensure_ascii=False) for r in test_results]
    datas["图谱召回2_case_id"] = [r["top_2_case_id"] for r in test_results]
    
    datas["测试是否成功"] = [r["success"] for r in test_results]
    datas["错误信息"] = [r.get("error", "") for r in test_results]
    
    datas.to_excel(output_file, index=False)
    logger.info(f"测试结果已保存到: {output_file}")
    
    success_count = sum(1 for r in test_results if r["success"])
    logger.info(f"测试完成! 成功: {success_count}/{len(test_results)}")
    
    return datas


def batch_test_sequential(
    input_file: str,
    output_file: str,
    query_column: int = 4,
    triples_column: int = 7,
    scene: str = "成都局",
    worker_id: int = 123,
    top_k: int = 5
):
    """
    批量测试接口（顺序版本）
    
    Args:
        input_file: 输入Excel文件路径
        output_file: 输出Excel文件路径
        query_column: 查询文本所在列索引
        triples_column: 三元组所在列索引
        scene: 场景名称
        worker_id: 工种ID
        top_k: 返回结果数量
    """
    logger.info(f"读取测试数据: {input_file}")
    datas = pd.read_excel(input_file)
    
    logger.info(f"数据行数: {len(datas)}")
    logger.info("开始批量测试（顺序模式）...")
    
    with TestClient(app) as client:
        test_results = []
        
        for idx, line in tqdm(enumerate(datas.loc[:, :].values), total=len(datas), desc="测试进度"):
            query = line[query_column]
            try:
                triples_str = str(line[triples_column])
                if pd.isna(triples_str) or triples_str == 'nan':
                    triples = []
                else:
                    triples = ast.literal_eval(triples_str)
            except Exception as e:
                logger.warning(f"第 {idx+1} 行解析三元组失败: {e}")
                triples = []
            
            result = process_single_query(client, query, triples, top_k, scene, worker_id)
            test_results.append(result)
    
    logger.info("整理测试结果...")
    datas["图谱召回case_id"] = [r["case_id_1"] for r in test_results]
    datas["图谱召回top_2"] = [json.dumps(r["results"], ensure_ascii=False) for r in test_results]
    datas["图谱召回2_case_id"] = [r["top_2_case_id"] for r in test_results]
    
    datas["测试是否成功"] = [r["success"] for r in test_results]
    datas["错误信息"] = [r.get("error", "") for r in test_results]
    
    datas.to_excel(output_file, index=False)
    logger.info(f"测试结果已保存到: {output_file}")
    
    success_count = sum(1 for r in test_results if r["success"])
    logger.info(f"测试完成! 成功: {success_count}/{len(test_results)}")
    
    return datas


def expand_with_dify(
    input_file: str,
    output_file: str,
    query_column_name: str = "标准化描述",
    graph_result_column: str = "图谱召回top_2",
    graph_result_col_index: int = None,
    max_workers: int = 5,
    user_id: str = "user_123"
):
    """
    批量调用 Dify API 扩展搜索结果
    
    Args:
        input_file: 输入Excel文件路径（包含 batch_test 结果）
        output_file: 输出Excel文件路径
        query_column_name: 查询文本列名
        graph_result_column: 图谱召回结果列名
        graph_result_col_index: 图谱召回结果列索引（备选）
        max_workers: 最大并行线程数
        user_id: Dify 用户ID
    """
    logger.info(f"读取测试结果数据: {input_file}")
    datas = pd.read_excel(input_file)
    
    logger.info(f"数据行数: {len(datas)}")
    logger.info(f"查询文本列: {query_column_name}")
    logger.info(f"图谱结果列: {graph_result_column}")
    logger.info(f"开始调用 Dify API 扩展结果，使用 {max_workers} 个并行线程...")
    
    def process_single_expand(query, graph_result):
        """
        处理单个扩展请求
        """
        try:
            if not graph_result or (isinstance(graph_result, str) and graph_result.strip() == ""):
                return {"success": False, "error": "图谱结果为空", "llm_answer": ""}
            
            parsed_list = None
            if isinstance(graph_result, str):
                try:
                    parsed_list = ast.literal_eval(graph_result)
                except Exception as e:
                    return {"success": False, "error": f"解析图谱结果失败: {str(e)}", "llm_answer": ""}
            elif isinstance(graph_result, list):
                parsed_list = graph_result
            else:
                return {"success": False, "error": f"图谱结果类型错误: {type(graph_result)}", "llm_answer": ""}
            
            if not parsed_list:
                return {"success": False, "error": "解析后图谱结果为空", "llm_answer": ""}
            
            answer = chat_with_dify_block_graph(query, parsed_list, user_id=user_id)
            
            return {
                "success": True,
                "error": "",
                "llm_answer": answer
            }
        
        except Exception as e:
            return {"success": False, "error": str(e), "llm_answer": ""}
    
    results = {}
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures_map = {}
        
        for idx, row in datas.iterrows():
            query = row.get(query_column_name, "")
            
            if graph_result_col_index is not None:
                graph_result = row.iloc[graph_result_col_index] if graph_result_col_index < len(row) else ""
            else:
                graph_result = row.get(graph_result_column, "")
            
            if pd.isna(query):
                query = ""
            
            future = executor.submit(process_single_expand, query, graph_result)
            futures_map[future] = idx
        
        for future in tqdm(as_completed(futures_map.keys()), total=len(futures_map), desc="Dify 扩展进度"):
            idx = futures_map[future]
            result = future.result()
            results[idx] = result
    
    logger.info("整理 Dify 扩展结果...")
    llm_answers = []
    success_flags = []
    errors = []
    
    for idx in range(len(datas)):
        if idx in results:
            result = results[idx]
            llm_answers.append(result.get("llm_answer", ""))
            success_flags.append(result.get("success", False))
            errors.append(result.get("error", ""))
        else:
            llm_answers.append("")
            success_flags.append(False)
            errors.append("索引越界")
    
    datas["Dify_扩展结果"] = llm_answers
    datas["Dify_调用成功"] = success_flags
    datas["Dify_错误信息"] = errors
    
    datas.to_excel(output_file, index=False)
    logger.info(f"Dify 扩展结果已保存到: {output_file}")
    
    success_count = sum(1 for flag in success_flags if flag)
    logger.info(f"Dify 调用完成! 成功: {success_count}/{len(success_flags)}")
    
    return datas


def expand_with_dify_sequential(
    input_file: str,
    output_file: str,
    query_column_name: str = "标准化描述",
    graph_result_column: str = "图谱召回top_2",
    graph_result_col_index: int = None,
    user_id: str = "user_123"
):
    """
    批量调用 Dify API 扩展结果（顺序版本）
    
    Args:
        input_file: 输入Excel文件路径
        output_file: 输出Excel文件路径
        query_column_name: 查询文本列名
        graph_result_column: 图谱召回结果列名
        graph_result_col_index: 图谱召回结果列索引（备选）
        user_id: Dify 用户ID
    """
    logger.info(f"读取测试结果数据: {input_file}")
    datas = pd.read_excel(input_file)
    
    logger.info(f"数据行数: {len(datas)}")
    logger.info("开始调用 Dify API 扩展结果（顺序模式）...")
    
    llm_answers = []
    success_flags = []
    errors = []
    
    for idx, row in tqdm(datas.iterrows(), total=len(datas), desc="Dify 扩展进度"):
        query = row.get(query_column_name, "")
        
        if graph_result_col_index is not None:
            graph_result = row.iloc[graph_result_col_index] if graph_result_col_index < len(row) else ""
        else:
            graph_result = row.get(graph_result_column, "")
        
        if pd.isna(query):
            query = ""
        
        try:
            if not graph_result or (isinstance(graph_result, str) and graph_result.strip() == ""):
                llm_answers.append("")
                success_flags.append(False)
                errors.append("图谱结果为空")
                continue
            
            parsed_list = None
            if isinstance(graph_result, str):
                try:
                    parsed_list = ast.literal_eval(graph_result)
                except Exception as e:
                    llm_answers.append("")
                    success_flags.append(False)
                    errors.append(f"解析图谱结果失败: {str(e)}")
                    continue
            elif isinstance(graph_result, list):
                parsed_list = graph_result
            else:
                llm_answers.append("")
                success_flags.append(False)
                errors.append(f"图谱结果类型错误: {type(graph_result)}")
                continue
            
            if not parsed_list:
                llm_answers.append("")
                success_flags.append(False)
                errors.append("解析后图谱结果为空")
                continue
            
            answer = chat_with_dify_block_graph(query, parsed_list, user_id=user_id)
            
            llm_answers.append(answer)
            success_flags.append(True)
            errors.append("")
        
        except Exception as e:
            llm_answers.append("")
            success_flags.append(False)
            errors.append(str(e))
    
    datas["Dify_扩展结果"] = llm_answers
    datas["Dify_调用成功"] = success_flags
    datas["Dify_错误信息"] = errors
    
    datas.to_excel(output_file, index=False)
    logger.info(f"Dify 扩展结果已保存到: {output_file}")
    
    success_count = sum(1 for flag in success_flags if flag)
    logger.info(f"Dify 调用完成! 成功: {success_count}/{len(success_flags)}")
    
    return datas


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="批量测试 search_graph_rag 接口")
    parser.add_argument("--input", "-i", type=str, default="../使用规则/测试结果/results_cleaned1203.xlsx",
                        help="输入Excel文件路径")
    parser.add_argument("--output", "-o", type=str, default="batch_test_results.xlsx",
                        help="输出Excel文件路径")
    parser.add_argument("--query-col", "-q", type=int, default=4,
                        help="查询文本所在列索引（从0开始）")
    parser.add_argument("--triples-col", "-t", type=int, default=7,
                        help="三元组所在列索引（从0开始）")
    parser.add_argument("--scene", "-s", type=str, default="成都局",
                        help="场景名称")
    parser.add_argument("--worker-id", "-w", type=int, default=123,
                        help="工种ID")
    parser.add_argument("--top-k", "-k", type=int, default=5,
                        help="返回结果数量")
    parser.add_argument("--workers", "-m", type=int, default=10,
                        help="最大并行线程数")
    parser.add_argument("--sequential", action="store_true",
                        help="使用顺序模式（不使用并行）")
    
    subparsers = parser.add_subparsers(dest="command", help="可用的命令")
    
    expand_parser = subparsers.add_parser("expand", help="调用 Dify API 扩展结果")
    expand_parser.add_argument("--input", "-i", type=str, default="batch_test_results.xlsx",
                              help="输入Excel文件路径（batch_test 结果）")
    expand_parser.add_argument("--output", "-o", type=str, default="batch_result.xlsx",
                              help="输出Excel文件路径")
    expand_parser.add_argument("--query-col-name", type=str, default="标准化描述",
                              help="查询文本列名")
    expand_parser.add_argument("--graph-col", type=str, default="图谱召回top_2",
                              help="图谱召回结果列名")
    expand_parser.add_argument("--graph-col-index", type=int, default=None,
                              help="图谱召回结果列索引（备选）")
    expand_parser.add_argument("--expand-workers", type=int, default=5,
                              help="Dify 扩展最大并行线程数")
    expand_parser.add_argument("--user-id", type=str, default="user_123",
                              help="Dify 用户ID")
    expand_parser.add_argument("--sequential", action="store_true",
                              help="使用顺序模式（不使用并行）")
    
    args = parser.parse_args()
    
    start_time = time.time()
    
    if args.command == "expand":
        logger.info("执行 Dify API 扩展任务...")
        if args.sequential:
            expand_with_dify_sequential(
                input_file=args.input,
                output_file=args.output,
                query_column_name=args.query_col_name,
                graph_result_column=args.graph_col,
                graph_result_col_index=args.graph_col_index,
                user_id=args.user_id
            )
        else:
            expand_with_dify(
                input_file=args.input,
                output_file=args.output,
                query_column_name=args.query_col_name,
                graph_result_column=args.graph_col,
                graph_result_col_index=args.graph_col_index,
                max_workers=args.expand_workers,
                user_id=args.user_id
            )
    else:
        if args.sequential:
            batch_test_sequential(
                input_file=args.input,
                output_file=args.output,
                query_column=args.query_col,
                triples_column=args.triples_col,
                scene=args.scene,
                worker_id=args.worker_id,
                top_k=args.top_k
            )
        else:
            batch_test_with_parallel(
                input_file=args.input,
                output_file=args.output,
                query_column=args.query_col,
                triples_column=args.triples_col,
                scene=args.scene,
                worker_id=args.worker_id,
                top_k=args.top_k,
                max_workers=args.workers
            )
    
    elapsed_time = time.time() - start_time
    logger.info(f"总耗时: {elapsed_time:.2f} 秒")


if __name__ == "__main__":
    main()
