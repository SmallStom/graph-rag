#!/usr/bin/env python3
"""
全量导入脚本 - 将导出的数据导入到新场景
用法: python import_all.py
"""

import json
import requests
import sys

# 配置
INPUT_FILE = "export_chengduju_2003661356189798401.json"
TARGET_SCENE = "chengduju_zhuanxiang"
BASE_URL = "http://192.168.1.234:8007"
BATCH_SIZE = 100  # 每批导入数量，避免请求过大

def clean_triple(triple: dict) -> dict:
    """清理三元组数据"""
    return {
        "head": str(triple.get("head", "")).strip() if triple.get("head") else "未知实体",
        "head_type": str(triple.get("head_type", "")).strip() if triple.get("head_type") else "Entity",
        "relation": str(triple.get("relation", "")).strip() if triple.get("relation") else "关联",
        "tail": str(triple.get("tail", "")).strip() if triple.get("tail") else "未知实体",
        "tail_type": str(triple.get("tail_type", "")).strip() if triple.get("tail_type") else "Entity",
        "chunk_ids": triple.get("chunk_ids", []) if isinstance(triple.get("chunk_ids"), list) else []
    }

def clean_case_data(case: dict) -> dict:
    """清理案例数据"""
    raw_triples = case.get("triples", [])
    if not isinstance(raw_triples, list):
        raw_triples = []
    
    # 过滤无效三元组
    valid_triples = []
    for t in raw_triples:
        if not isinstance(t, dict):
            continue
        cleaned = clean_triple(t)
        if cleaned["head"] == "未知实体" or cleaned["tail"] == "未知实体":
            continue
        valid_triples.append(cleaned)
    
    if not valid_triples:
        return None
    
    # 处理 worker_ids
    worker_ids = case.get("worker_ids", [])
    if not isinstance(worker_ids, list):
        worker_ids = []
    worker_ids = [int(wid) for wid in worker_ids if isinstance(wid, (int, float, str)) and int(wid) > 0]
    if not worker_ids:
        worker_ids = [1]
    
    return {
        "case_id": str(case.get("case_id", "")).strip() if case.get("case_id") else f"case_{id(case)}",
        "name": str(case.get("name", "")).strip() if case.get("name") else "未命名案例",
        "scene": TARGET_SCENE,
        "worker_ids": worker_ids,
        "triples": valid_triples
    }

def import_batch(batch_data: list, batch_num: int, total_batches: int) -> bool:
    """导入一批数据"""
    url = f"{BASE_URL}/import-bulk"
    
    print(f"\n📤 正在导入第 {batch_num}/{total_batches} 批 ({len(batch_data)} 条)...")
    
    try:
        response = requests.post(
            url,
            json=batch_data,
            params={"scene": TARGET_SCENE},
            timeout=300
        )
        response.raise_for_status()
        result = response.json()
        
        if result.get("code") == 200:
            imported_count = result.get("data", {}).get("imported_count", 0)
            print(f"   ✅ 成功导入 {imported_count} 条")
            return True
        else:
            print(f"   ❌ 导入失败: {result.get('message', '未知错误')}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"   ❌ 请求失败: {e}")
        return False

def main():
    print("=" * 60)
    print("🚀 全量数据导入工具")
    print("=" * 60)
    
    # 读取数据
    print(f"\n📖 正在读取数据文件...")
    try:
        with open(INPUT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"❌ 文件不存在: {INPUT_FILE}")
        return False
    except json.JSONDecodeError as e:
        print(f"❌ JSON解析失败: {e}")
        return False
    
    total_count = len(data)
    print("=" * 60)
    print(f"📁 源文件: {INPUT_FILE}")
    print(f"📂 源场景: {data[0].get('scene')}")
    print(f"🎯 目标场景: {TARGET_SCENE}")
    print(f"🌐 服务地址: {BASE_URL}")
    print(f"📦 批次大小: {BATCH_SIZE}")
    print("=" * 60)
    print(f"✓ 共读取 {total_count} 条原始数据")
    
    # 清理数据
    print(f"\n🧹 正在清理数据...")
    cleaned_data = []
    skipped_count = 0
    
    for i, case in enumerate(data):
        if not isinstance(case, dict):
            skipped_count += 1
            continue

        if case.get("name") == "动车司机是来测试标准导入的":
            skipped_count += 1
            continue
        
        cleaned_case = clean_case_data(case)
        if cleaned_case is None:
            skipped_count += 1
            continue
        
        cleaned_data.append(cleaned_case)
    
    valid_count = len(cleaned_data)
    print(f"✓ 有效数据: {valid_count} 条")
    print(f"⚠️  跳过数据: {skipped_count} 条")
    
    if valid_count == 0:
        print("❌ 没有有效数据可以导入")
        return False
    
    # 确认导入
    print(f"\n⚠️  即将导入 {valid_count} 条数据到场景 '{TARGET_SCENE}'")
    confirm = input("确认开始导入? (输入 'yes' 确认): ")
    if confirm.lower() != "yes":
        print("操作已取消")
        return False
    
    # 分批导入
    print(f"\n🚀 开始导入...")
    total_batches = (valid_count + BATCH_SIZE - 1) // BATCH_SIZE
    success_count = 0
    fail_count = 0
    
    for i in range(0, valid_count, BATCH_SIZE):
        batch = cleaned_data[i:i + BATCH_SIZE]
        batch_num = i // BATCH_SIZE + 1
        
        if import_batch(batch, batch_num, total_batches):
            success_count += len(batch)
        else:
            fail_count += len(batch)
    
    # 汇总
    print("\n" + "=" * 60)
    print("📊 导入完成!")
    print(f"   ✅ 成功: {success_count} 条")
    print(f"   ❌ 失败: {fail_count} 条")
    print("=" * 60)
    
    return fail_count == 0

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
