from math import cos
import os

import pandas as pd
from app import RailwayGraphRAG
import requests
import json

NEO4J_URI = "bolt://192.168.1.234:7687"
NEO4J_AUTH = (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", ""))
DEFAULT_SCENE = "chengduju"
DIFY_API_KEY_STANDARD = os.getenv("DIFY_API_KEY_STANDARD", "")
DIFY_API_KEY_ENTITIES = os.getenv("DIFY_API_KEY_ENTITIES", "")
DIFY_API_KEY_ENTITY_EXTRACT = os.getenv("DIFY_API_KEY_ENTITY_EXTRACT", "")


def chat_with_dify_block_standard(api_key=None, query="", conversation_id=None, user_id="user_123"):
    """
    调用 Dify chat-messages 接口（阻塞响应）
    """
    api_key = api_key or DIFY_API_KEY_STANDARD
    url = "http://192.168.1.240:8060/v1/chat-messages"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "inputs": {},
        "query": query,
        "response_mode": "blocking",
        "conversation_id": conversation_id,
        "user": user_id
    }
    
    response = requests.post(url, headers=headers, json=payload)
    response.raise_for_status()
    answer = response.json().get('answer', '')
    
    return answer


def chat_with_dify_block_entities(query, entities, conversation_id=None, user_id="user_123"):
    """
    调用 Dify chat-messages 接口（阻塞响应）
    :param entities: 需要传递的长字符串参数 (对应 Dify 提示词编排中的变量名)
    """
    url = "http://192.168.1.240:8060/v1/chat-messages"
    api_key = DIFY_API_KEY_ENTITIES
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        # 核心修改：将 external data 或变量放入 inputs 中
        # 注意：这里的 key "entities" 必须和你 Dify 应用提示词编排中设置的变量名一致
        "inputs": {
            "entityiesList": entities
        },
        "query": query,
        "response_mode": "blocking",
        "conversation_id": conversation_id,
        "user": user_id
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status() # 检查 HTTP 请求是否成功
        
        # 获取返回结果
        result_json = response.json()
        answer = result_json.get('answer', '')
        
        return answer
        
    except requests.exceptions.RequestException as e:
        print(f"请求发生错误: {e}")
        return {"answer": []}

def read_excel():
    file_name = "test.xlsx"
    steps = 3
    datas = pd.read_excel(file_name)
    results = []
    for line in datas.values.tolist():
        query, standard, standard_id = line
        biaozhun_desc_key = DIFY_API_KEY_STANDARD
        standard_desc = chat_with_dify_block_standard(biaozhun_desc_key, query)
        entity_extract_key = DIFY_API_KEY_ENTITY_EXTRACT
        entity_json = chat_with_dify_block_standard(entity_extract_key, standard_desc)
        triplets = chat_with_dify_block_entities(standard_desc, entity_json)
        try:
            triplets = json.loads(triplets)
        except Exception as e:
            print(f"执行报错了：{e}")
        # print(f"Extracted triplets string: {triplets}")
        emb_result = rag.search_by_embedding(standard_desc)
        tri_result = rag.search_by_graph_structure(triplets)

        results.append([query, standard, standard_id, emb_result, tri_result, standard_desc, entity_json, triplets])

    pd_data = pd.DataFrame(results, columns=["问题描述", "违反标准", "标准编号", "图谱向量检索结果", "三元组检索结果", "标准化描述", "抽出的实体", "抽出的三元组"])
    pd_data.to_excel("results.xlsx", index=False)


if __name__=="__main__":
    import numpy as np
    rag = RailwayGraphRAG(NEO4J_URI, NEO4J_AUTH)
    tri = [{'head': '司机', 'head_type': 'Personnel', 'relation': 'fails_to_perform', 'tail': '确认-操作-再确认', 'tail_type': 'OperationStandard'}, {'head': '司机', 'head_type': 'Personnel', 'relation': 'fails_to_perform', 'tail': '程序呼唤确认', 'tail_type': 'OperationStandard'}]
    result = rag.search_by_graph_structure(tri)
    print(result)
    # query = "fails_to_perform"
    # query_list = [" ".join(query.split("_")), "未确认", "确认", "确认失败", "失败确认"]
    # def cosine_similarity(a, b):
    #     """计算两个向量的余弦相似度"""
    #     dot_product = np.dot(a, b)
    #     norm_a = np.linalg.norm(a)
    #     norm_b = np.linalg.norm(b)
    #     return dot_product / (norm_a * norm_b)

    # emb = rag.get_ollama_embedding(query)
    # for emb2 in query_list:
    #     emb2 = rag.get_ollama_embedding(emb2)
    #     similarity = cosine_similarity(emb, emb2)
    #     print(similarity)
    # read_excel()
    rag.close()