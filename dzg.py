import json
import os

import requests

API_BASE_URL = "http://192.168.1.234:8007"
DIFY_API_KEY_STANDARD = os.getenv("DIFY_API_KEY_STANDARD", "")
DIFY_API_KEY_TRIPLES = os.getenv("DIFY_API_KEY_TRIPLES", "")
DIFY_API_KEY_FILTER = os.getenv("DIFY_API_KEY_FILTER", "")

TEST_SCENE = "chengduju_2003661356189798401"
TEST_WORKER_ID = 1
TEST_CASE_ID = "2"
conversation_id = ""
# conversation_id = str(uuid.uuid4())
user_id = "user_123"


def test_all_pipeline(query):
    def standard_pipeline(query):
        """
        调用 Dify chat-messages 接口（阻塞响应）
        :param entities: 需要传递的长字符串参数 (对应 Dify 提示词编排中的变量名)
        """
        url = "http://192.168.1.240:8060/v1/chat-messages"
        api_key = DIFY_API_KEY_STANDARD
        
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "inputs": {},
            "query": query,
            "response_mode": "blocking",
            "conversation_id": conversation_id,
            "user": user_id,
            "files": []
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            
            result_json = response.json()
            answer = result_json.get('answer', '')
            
            return answer
            
        except requests.exceptions.RequestException as e:
            print(f"请求发生错误: {e}")
            print(f"响应状态码: {response.status_code if 'response' in locals() else 'N/A'}")
            print(f"响应内容: {response.text if 'response' in locals() else 'N/A'}")
            return {"answer": []}

    def triples_pipeline(query):
        """
        调用 Dify chat-messages 接口（阻塞响应）
        :param entities: 需要传递的长字符串参数 (对应 Dify 提示词编排中的变量名)
        """
        url = "http://192.168.1.240:8060/v1/chat-messages"
        api_key = DIFY_API_KEY_TRIPLES
        
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "inputs": {},
            "query": query,
            "response_mode": "blocking",
            "conversation_id": conversation_id,
            "user": user_id,
            "files": []
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            
            result_json = response.json()
            answer = result_json.get('answer', '')
            
            return answer
            
        except requests.exceptions.RequestException as e:
            print(f"请求发生错误: {e}")
            print(f"响应状态码: {response.status_code if 'response' in locals() else 'N/A'}")
            print(f"响应内容: {response.text if 'response' in locals() else 'N/A'}")
            return {"answer": []}

    def search_pipeline(search_data):
        """
        调用 Dify chat-messages 接口（阻塞响应）
        :param entities: 需要传递的长字符串参数 (对应 Dify 提示词编排中的变量名)
        """
        url = f"{API_BASE_URL}/search"
        response = requests.post(url, json=search_data)
        result = response.json().get('data', []).get("results", [])
        return result

    def result_filter(query, graph_results, conversation_id=None, user_id="user_123"):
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
            "inputs": {
                "graphResult": json.dumps(graph_results, ensure_ascii=False)
            },
            "query": query,
            "response_mode": "blocking",
            "conversation_id": conversation_id,
            "user": user_id,
            "files": []
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            
            result_json = response.json()
            answer = result_json.get('answer', '')
            
            return answer
            
        except requests.exceptions.RequestException as e:
            print(f"请求发生错误: {e}")
            print(f"响应状态码: {response.status_code if 'response' in locals() else 'N/A'}")
            print(f"响应内容: {response.text if 'response' in locals() else 'N/A'}")
            return {"answer": []}

    standard_result = standard_pipeline(query)
    print(f"标准化描述为：{standard_result}")
    triples_result = triples_pipeline(standard_result)
    print(f"三元组为：{triples_result}")
    search_data = {
        "query_text": standard_result,
        "extracted_triples": json.loads(triples_result),
        "top_k": 5,
        "scene": TEST_SCENE,
        "worker_id": TEST_WORKER_ID
    }
    search_result = search_pipeline(search_data)
    print(f"搜索结果为：{search_result}")
    result = result_filter(query, search_result, conversation_id=conversation_id, user_id=user_id)
    print(f"过滤结果为：{result}")
    return result




if __name__ == "__main__":
    query = "备品值乘。2026年2月26日03:20-08:20添乘渝厦高速线0D781/DJ781次，重庆东动车所-张家界西，CR400AF-J-0002,司机：欧循杰。添乘检查发现司机欧循杰未按固定携带春运调图提示卡及春运调图注意事项。"
    result = test_all_pipeline(query)
    print(result)
    # test = "[0, 1, 2]"
    # test = json.loads(test)
    # test[1] = str(test[1])
    # test = json.dumps(test, ensure_ascii=False)
    # print(test)
