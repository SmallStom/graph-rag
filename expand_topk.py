import json
import os

import pandas as pd
import ast
import requests

DIFY_API_KEY_FILTER = os.getenv("DIFY_API_KEY_FILTER", "")


def chat_with_dify_block_graph(query, graph_results, conversation_id=None, user_id="user_123"):
    """
    调用 Dify chat-messages 接口（阻塞响应）
    :param entities: 需要传递的长字符串参数 (对应 Dify 提示词编排中的变量名)
    """
    url = "http://192.168.1.240:8060/v1/chat-messages"
    api_key = DIFY_API_KEY_FILTER
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        # 核心修改：将 external data 或变量放入 inputs 中
        # 注意：这里的 key "entities" 必须和你 Dify 应用提示词编排中设置的变量名一致
        "inputs": {
            "graphResult": json.dumps(graph_results, ensure_ascii=False)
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

if __name__ == "__main__":
    # 读取原始 Excel
    df = pd.read_excel("tup_results_cleaned1208-entity-加权重惩罚-top5.xlsx")

    # 假设存放 list 的列名是 target_column
    target_col = "图谱召回top_2"     # 你把这里替换成真实列名

    # 用来收集最深的 list 长度
    max_len = 0

    # 先把字符串解析成 Python list
    parsed_lists = []

    for x in df[target_col]:
        if pd.isna(x):
            parsed_lists.append([])
            continue
        try:
            parsed_list = ast.literal_eval(x)
            parsed_lists.append(parsed_list)
            max_len = max(max_len, len(parsed_list))
        except:
            parsed_lists.append([])

    # 为每行构造 case_id_n 列
    for i in range(1, max_len + 1):
        col_name = f"case_id_{i}"
        df[col_name] = [
            row[i-1]["case_id"] if len(row) >= i else "" 
            for row in parsed_lists
        ]

    llm_results = []
    test = True
    for line in df[["标准化描述", "图谱召回top_2"]].values:
        query, graph_result = line[0], line[1]
        parsed_list = ast.literal_eval(graph_result)
        if test:
            llm_result = chat_with_dify_block_graph(query, parsed_list)
            llm_results.append(llm_result)

    df["llm_results"] = llm_results
    # print(llm_results[:3])

    # 保存结果
    df.to_excel("result1208-llm.xlsx", index=False)

    print("解析完成，结果已保存为 result.xlsx")
