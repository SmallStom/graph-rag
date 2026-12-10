import functools
from collections import Counter
from typing import List

from config.relations_map import RELATIONS_MAP, ENTITY_MAP
from log_config import logger

# 1. 定义一个通用的校验装饰器
def validate_params(check_logic):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # 执行校验逻辑
            # args[0] 通常是 self (如果是类方法)
            check_logic(*args, **kwargs)
            return func(*args, **kwargs)
        return wrapper
    return decorator

# 2. 具体的校验逻辑函数
def check_search_params(*args, **kwargs):
    scene = kwargs.get('scene')
    top_k = kwargs.get('top_k')
    
    # 逻辑校验：值是否合法
    valid_scenes = ["SCENE_A", "SCENE_B", "DEFAULT"]
    if scene not in valid_scenes:
        raise ValueError(f"非法场景值: {scene}")
        
    if top_k is not None and (top_k <= 0 or top_k > 100):
        raise ValueError("top_k 必须在 1-100 之间")


def check_triples_relations(triples: List[dict]):
    filter_triples = []
    filtered_count = 0
    invalid_head_types = Counter()
    invalid_tail_types = Counter()
    invalid_relations = Counter()

    for triple in triples:
        if triple['head_type'] not in ENTITY_MAP:
            invalid_head_types[triple['head_type']] += 1
            filtered_count += 1
            continue
        if triple['relation'] not in RELATIONS_MAP:
            invalid_relations[triple['relation']] += 1
            filtered_count += 1
            continue
        if triple["tail_type"] not in ENTITY_MAP:
            invalid_tail_types[triple["tail_type"]] += 1
            filtered_count += 1
            continue
        filter_triples.append(triple)

    if filtered_count:
        logger.warning(
            f"三元组过滤: 输入 {len(triples)} 条，保留 {len(filter_triples)} 条，过滤 {filtered_count} 条"
            f" | 未知头实体类型: {dict(invalid_head_types)}"
            f" | 未知尾实体类型: {dict(invalid_tail_types)}"
            f" | 未知关系: {dict(invalid_relations)}"
        )

    return filter_triples


