import json
from typing import List, Dict, Any

def merge_json_files(file_paths: List[str], output_path: str) -> None:
    """
    合并多个JSON文件，根据case_id和name去重，同时确保triples数据唯一
    
    Args:
        file_paths: JSON文件路径列表
        output_path: 合并后的输出文件路径
    """
    # 用于存储合并后的数据，键为 (case_id, name) 元组
    merged_dict: Dict[tuple, Dict[str, Any]] = {}
    
    for file_path in file_paths:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            for item in data:
                case_id = item.get('case_id')
                name = item.get('name')
                triples = item.get('triples', [])
                
                # 跳过无效记录
                if not case_id or not name:
                    print(f"跳过无效记录: {item}")
                    continue
                # TODO 这儿要过滤现在平台没有的数据
                if case_id == 1:
                    continue
                
                key = (case_id, name)
                
                if key not in merged_dict:
                    # 新记录，直接添加
                    merged_dict[key] = item
                else:
                    # 已存在，合并triples并去重
                    existing_triples = merged_dict[key].get('triples', [])
                    all_triples = existing_triples + triples
                    
                    # 对triples去重（基于所有字段的值）
                    unique_triples_set = set()
                    unique_triples = []
                    
                    for triple in all_triples:
                        # 将字典转换为可哈希的frozenset来去重
                        # 注意：字典的值必须是不可变类型（如字符串）
                        triple_items = frozenset(triple.items())
                        
                        if triple_items not in unique_triples_set:
                            unique_triples_set.add(triple_items)
                            unique_triples.append(triple)
                    
                    merged_dict[key]['triples'] = unique_triples
                    
        except FileNotFoundError:
            print(f"文件未找到: {file_path}")
        except json.JSONDecodeError as e:
            print(f"JSON解析错误 {file_path}: {e}")
        except Exception as e:
            print(f"处理文件时出错 {file_path}: {e}")
    
    # 转换为列表并保存到输出文件
    merged_result = list(merged_dict.values())
    
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(merged_result, f, ensure_ascii=False, indent=4)
        print(f"合并完成！共 {len(merged_result)} 条记录，已保存到 {output_path}")
    except Exception as e:
        print(f"保存文件时出错: {e}")

# 使用示例
if __name__ == "__main__":
    # 定义要合并的JSON文件列表
    input_files = [
        "../../output/relation/relations_init0.json",
        "../../output/relation/relations_init1.json",
        "../../output/relation/relations_init2.json",
        "../../output/relation/relations_init3.json",
        "../../output/relation/relations_init4.json"
    ]
    
    # 定义输出文件路径
    output_file = "merged_result.json"
    
    # 执行合并
    merge_json_files(input_files, output_file)