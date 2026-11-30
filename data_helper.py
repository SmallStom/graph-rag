#!/usr/bin/env python3
"""
数据管理辅助脚本
用于导出、删除和导入场景数据

使用方法:
    python data_helper.py export --scene chengduju --output export_data.json
    python data_helper.py delete --scene chengduju
    python data_helper.py import --scene chengduju --input export_data.json
"""

import os
import json
import argparse
from pathlib import Path
from typing import Optional
# from dotenv import load_dotenv
import requests


def load_env():
    # """加载 .env 文件中的环境变量"""
    # env_path = Path(__file__).parent / ".env"
    # if env_path.exists():
    #     load_dotenv(env_path)
    #     print(f"✓ 已加载环境变量: {env_path}")
    # else:
    #     print(f"⚠ 未找到 .env 文件: {env_path}")
    
    # 获取服务地址
    # host = os.getenv("APP_HOST", "0.0.0.0")
    # port = os.getenv("APP_PORT", "8007")
    host = "192.168.1.234"
    port = "8007"
    # 如果 host 是 0.0.0.0，使用 localhost 访问
    if host == "0.0.0.0":
        host = "localhost"
    return f"http://{host}:{port}"


def export_data(base_url: str, scene: str, output_file: str, worker_id: Optional[int] = None):
    """
    方法1: 导出场景数据
    
    Args:
        base_url: 服务基础URL
        scene: 场景名称
        output_file: 输出文件路径
        worker_id: 可选的工种ID过滤
    """
    url = f"{base_url}/export"
    params = {"scene": scene}
    if worker_id:
        params["worker_id"] = worker_id
    
    print(f"\n📤 正在导出场景 '{scene}' 的数据...")
    if worker_id:
        print(f"   过滤条件: worker_id={worker_id}")
    
    try:
        response = requests.get(url, params=params, timeout=60)
        response.raise_for_status()
        result = response.json()
        
        if result.get("code") == 200:
            data = result.get("data", {})
            all_datas = data.get("all_datas", [])
            count = data.get("count", 0)
            
            # 保存到文件
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(all_datas, f, ensure_ascii=False, indent=2)
            
            print(f"✓ 导出成功! 共 {count} 条数据")
            print(f"✓ 数据已保存到: {output_file}")
            return True
        else:
            print(f"✗ 导出失败: {result.get('message', '未知错误')}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"✗ 请求失败: {e}")
        return False
    except json.JSONDecodeError as e:
        print(f"✗ JSON解析失败: {e}")
        return False


def delete_scene(base_url: str, scene: str):
    """
    方法2: 删除整个场景的所有数据
    
    Args:
        base_url: 服务基础URL
        scene: 场景名称
    """
    url = f"{base_url}/scene/{scene}"
    
    print(f"\n🗑️  正在删除场景 '{scene}' 的所有数据...")
    print("⚠️  此操作不可恢复，请确认已备份重要数据!")
    
    confirm = input(f"确认删除场景 '{scene}'? (输入 'yes' 确认): ")
    if confirm.lower() != "yes":
        print("操作已取消")
        return False
    
    try:
        response = requests.delete(url, timeout=30)
        response.raise_for_status()
        result = response.json()
        
        if result.get("code") == 200:
            print(f"✓ 删除成功: {result.get('message')}")
            return True
        else:
            print(f"✗ 删除失败: {result.get('message', '未知错误')}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"✗ 请求失败: {e}")
        return False


def clean_triple(triple: dict) -> dict:
    """清理三元组数据，确保所有必填字段有效"""
    cleaned = {
        "head": str(triple.get("head", "")).strip() if triple.get("head") else "未知实体",
        "head_type": str(triple.get("head_type", "")).strip() if triple.get("head_type") else "Entity",
        "relation": str(triple.get("relation", "")).strip() if triple.get("relation") else "关联",
        "tail": str(triple.get("tail", "")).strip() if triple.get("tail") else "未知实体",
        "tail_type": str(triple.get("tail_type", "")).strip() if triple.get("tail_type") else "Entity",
        "chunk_ids": triple.get("chunk_ids", []) if isinstance(triple.get("chunk_ids"), list) else []
    }
    return cleaned


def clean_case_data(case: dict, target_scene: str) -> dict:
    """清理案例数据，确保符合导入格式要求"""
    # 获取原始triples并清理
    raw_triples = case.get("triples", [])
    if not isinstance(raw_triples, list):
        raw_triples = []
    
    # 过滤掉无效的三元组（head和tail都为空的情况）
    valid_triples = []
    for t in raw_triples:
        if not isinstance(t, dict):
            continue
        cleaned = clean_triple(t)
        # 如果head和tail都是默认值，跳过这个三元组
        if cleaned["head"] == "未知实体" or cleaned["tail"] == "未知实体":
            continue
        valid_triples.append(cleaned)
    
    # 如果没有有效的三元组，返回None表示跳过此案例
    if not valid_triples:
        return None
    
    # 确保worker_ids是列表
    worker_ids = case.get("worker_ids", [])
    if not isinstance(worker_ids, list):
        worker_ids = []
    # 过滤掉非整数或小于等于0的ID
    worker_ids = [int(wid) for wid in worker_ids if isinstance(wid, (int, float, str)) and int(wid) > 0]
    
    # 如果worker_ids为空，添加一个默认值
    if not worker_ids:
        worker_ids = [1]
    
    cleaned_case = {
        "case_id": str(case.get("case_id", "")).strip() if case.get("case_id") else f"case_{id(case)}",
        "name": str(case.get("name", "")).strip() if case.get("name") else "未命名案例",
        "scene": target_scene,
        "worker_ids": worker_ids,
        "triples": valid_triples
    }
    
    return cleaned_case


def import_data(base_url: str, scene: str, input_file: str):
    """
    方法3: 批量导入数据
    
    Args:
        base_url: 服务基础URL
        scene: 场景名称
        input_file: 输入文件路径（方法1导出的JSON文件）
    """
    url = f"{base_url}/import-bulk"
    
    print(f"\n📥 正在导入数据到场景 '{scene}'...")
    
    # 读取数据文件
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"✗ 文件不存在: {input_file}")
        return False
    except json.JSONDecodeError as e:
        print(f"✗ JSON解析失败: {e}")
        return False
    
    if not isinstance(data, list):
        print("✗ 数据格式错误: 期望是一个数组")
        return False
    
    if len(data) == 0:
        print("✗ 数据为空")
        return False
    
    print(f"   读取到 {len(data)} 条原始数据")
    
    # 清理和验证数据
    cleaned_data = []
    skipped_count = 0
    for i, case in enumerate(data):
        if not isinstance(case, dict):
            print(f"   ⚠ 跳过第 {i+1} 条: 数据格式错误")
            skipped_count += 1
            continue
        
        cleaned_case = clean_case_data(case, scene)
        if cleaned_case is None:
            print(f"   ⚠ 跳过第 {i+1} 条 (case_id={case.get('case_id', 'unknown')}): 无有效三元组")
            skipped_count += 1
            continue
        
        cleaned_data.append(cleaned_case)
    
    if not cleaned_data:
        print("✗ 没有有效的数据可以导入")
        return False
    
    print(f"   清理后剩余 {len(cleaned_data)} 条有效数据 (跳过 {skipped_count} 条)")
    
    # 发送导入请求
    try:
        response = requests.post(
            url, 
            json=cleaned_data, 
            params={"scene": scene},
            timeout=3600000
        )
        response.raise_for_status()
        result = response.json()
        
        if result.get("code") == 200:
            imported_count = result.get("data", {}).get("imported_count", 0)
            print(f"✓ 导入成功! 共导入 {imported_count} 条数据")
            return True
        else:
            print(f"✗ 导入失败: {result.get('message', '未知错误')}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"✗ 请求失败: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="数据管理辅助脚本 - 导出、删除和导入场景数据",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 导出数据
  python data_helper.py export --scene chengduju --output export_data.json

  # 删除场景数据
  python data_helper.py delete --scene chengduju

  # 导入数据
  python data_helper.py import --scene chengduju --input export_data.json
        """
    )
    
    subparsers = parser.add_subparsers(dest="command", help="可用命令")
    
    # export 命令
    export_parser = subparsers.add_parser("export", help="导出场景数据")
    export_parser.add_argument("--scene", required=True, help="场景名称")
    export_parser.add_argument("--output", required=True, help="输出文件路径")
    export_parser.add_argument("--worker-id", type=int, help="可选：按工种ID过滤")
    
    # delete 命令
    delete_parser = subparsers.add_parser("delete", help="删除场景所有数据")
    delete_parser.add_argument("--scene", required=True, help="场景名称")
    
    # import 命令
    import_parser = subparsers.add_parser("import", help="批量导入数据")
    import_parser.add_argument("--scene", required=True, help="场景名称")
    import_parser.add_argument("--input", required=True, help="输入文件路径（JSON格式）")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # 加载环境变量并获取服务地址
    base_url = load_env()
    print(f"✓ 服务地址: {base_url}")
    
    # 执行对应命令
    success = False
    if args.command == "export":
        success = export_data(base_url, args.scene, args.output, args.worker_id)
    elif args.command == "delete":
        success = delete_scene(base_url, args.scene)
    elif args.command == "import":
        success = import_data(base_url, args.scene, args.input)
    
    # 返回退出码
    exit(0 if success else 1)


if __name__ == "__main__":
    main()
