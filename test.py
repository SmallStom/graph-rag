import json
import os
import requests
import uuid
import traceback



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


def set_api_url(url):
    """设置远程服务器地址"""
    global API_BASE_URL
    API_BASE_URL = url
    print(f"API 地址已设置为: {API_BASE_URL}")


def test_health():
    """测试服务健康状态"""
    url = f"{API_BASE_URL}/docs"
    
    response = requests.get(url)
    
    if response.status_code in [200, 404]:
        print(f"✓ 服务运行正常，状态码: {response.status_code}")
        return True
    else:
        print(f"✗ 服务异常，状态码: {response.status_code}")
        return False


def test_search_graph_rag():
    """测试搜索接口"""
    url = f"{API_BASE_URL}/search"
    
    search_data = {
        "query_text": "设备故障未汇总分析.",
        "extracted_triples": [
            {
        "head": "设备故障",
        "head_type": "EquipmentFault",
        "relation": "fails_to_perform",
        "tail": "汇总分析",
        "tail_type": "OperationAction",
      }
        ],
        "top_k": 3,
        "scene": TEST_SCENE,
        "worker_id": TEST_WORKER_ID
    }
    
    response = requests.post(url, json=search_data)
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    assert result["status"] == "success", f"搜索失败: {result}"
    assert "data" in result, "响应中缺少 data 字段"
    
    print("搜索测试通过!")
    print(f"查询文本: {search_data['query_text']}")
    print(f"返回结果数量: {len(result['data'])}")
    return result


def test_search_with_worker_filter():
    """测试带工种过滤的搜索接口"""
    url = f"{API_BASE_URL}/search"
    
    search_data = {
        "query_text": "司机的操作规范",
        "extracted_triples": [
            {
                "head": "司机",
                "head_type": "Personnel",
                "relation": "operates",
                "tail": "列车",
                "tail_type": "Equipment"
            }
        ],
        "top_k": 5,
        "scene": TEST_SCENE,
        "worker_id": TEST_WORKER_ID
    }
    
    response = requests.post(url, json=search_data)
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    assert result["status"] == "success"
    
    print("工种过滤搜索测试通过!")
    print(f"工种ID过滤: {search_data['worker_id']}")
    print(f"返回结果数量: {len(result['data'])}")
    return result


def test_ingest_case():
    """测试导入单个 Case 数据接口"""
    url = f"{API_BASE_URL}/ingest"
    
    case_data = {
        "case_id": TEST_CASE_ID,
        "name": "测试案例-司机进站规范",
        "worker_ids": [TEST_WORKER_ID],
        "scene": TEST_SCENE,
        "triples": [
            {
                "head": "司机",
                "head_type": "Personnel",
                "relation": "fails_to_peform",
                "tail": "呼唤禁停注意",
                "tail_type": "TechnicalTerm",
                "chunk_ids": [1, 2]
            },
            {
                "head": "禁停区",
                "head_type": "TechnicalTerm",
                "relation": "Spatial",
                "tail": "进站前",
                "tail_type": "TechnicalTerm",
                "chunk_ids": [1]
            }
        ]
    }
    
    response = requests.post(url, json=case_data)
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    assert result["status"] == "success", f"导入失败: {result}"
    assert result["case_id"] == TEST_CASE_ID
    
    print("导入 Case 测试通过!")
    print(f"案例ID: {case_data['case_id']}")
    print(f"案例名称: {case_data['name']}")
    print(f"场景: {case_data['scene']}")
    return result


def test_import_bulk():
    """测试批量导入接口"""
    url = f"{API_BASE_URL}/import-bulk"
    
    bulk_data = [
        {
            "case_id": "2001",
            "name": "批量测试案例1",
            "worker_ids": [TEST_WORKER_ID],
            "scene": TEST_SCENE,
            "triples": [
                {
                    "head": "列车",
                    "head_type": "Equipment",
                    "relation": "operates_on",
                    "tail": "轨道",
                    "tail_type": "Infrastructure",
                    "chunk_ids": [1]
                }
            ]
        },
        {
            "case_id": "2002",
            "name": "批量测试案例2",
            "worker_ids": [TEST_WORKER_ID],
            "scene": TEST_SCENE,
            "triples": [
                {
                    "head": "调度员",
                    "head_type": "Personnel",
                    "relation": "issues",
                    "tail": "指令",
                    "tail_type": "Document",
                    "chunk_ids": [2]
                }
            ]
        }
    ]
    
    response = requests.post(url, json=bulk_data, params={"scene": TEST_SCENE})
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    assert result["status"] == "success", f"批量导入失败: {result}"
    assert result["imported_count"] == 2
    
    print("批量导入测试通过!")
    print(f"导入数量: {result['imported_count']}")
    return result


def test_export_data():
    """测试导出数据接口"""
    url = f"{API_BASE_URL}/export"
    
    response = requests.get(url, params={"scene": TEST_SCENE})
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    assert result["status"] == "success", f"导出失败: {result}"
    assert "data" in result
    
    print("导出数据测试通过!")
    print(f"场景: {TEST_SCENE}")
    print(f"导出数据数量: {result['count']}")
    return result


def test_update_worker_id():
    """测试更新工种 ID 接口"""
    url = f"{API_BASE_URL}/worker/update"
    
    update_data = {
        "old_id": TEST_WORKER_ID,
        "new_id": 888,
        "scene": TEST_SCENE
    }
    
    response = requests.put(url, json=update_data)
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    print(f"更新工种 ID 测试结果: {result}")
    print(f"旧工种ID: {update_data['old_id']} -> 新工种ID: {update_data['new_id']}")
    return result


def test_delete_scene():
    """测试删除场景数据接口"""
    url = f"{API_BASE_URL}/scene/{TEST_SCENE}"
    
    response = requests.delete(url)
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    assert result["status"] == "success", f"删除场景失败: {result}"
    
    print(f"删除场景测试通过!")
    print(f"已删除场景: {TEST_SCENE}")
    return result


def test_delete_worker():
    """测试删除工种关联并清理孤儿数据接口"""
    url = f"{API_BASE_URL}/worker/888"
    
    response = requests.delete(url, params={"scene": TEST_SCENE})
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    print(f"删除工种关联测试结果: {result}")
    return result


def test_delete_chunk():
    """测试按 chunk_id 删除并清理孤儿节点接口"""
    url = f"{API_BASE_URL}/chunk/999"
    
    response = requests.delete(url)
    
    assert response.status_code == 200, f"请求失败，状态码: {response.status_code}, 详情: {response.text}"
    
    result = response.json()
    print(f"删除 chunk 测试结果: {result}")
    return result


def run_all_tests():
    """运行所有测试"""
    print("=" * 60)
    print(f"开始运行 API 接口测试 (服务器: {API_BASE_URL})")
    print("=" * 60)
    
    if not test_health():
        print("\n服务未运行，请检查服务器地址或启动服务")
        return False
    
    tests = [
        # ("导入单个 Case", test_ingest_case),
        # ("批量导入", test_import_bulk),
        # ("导出数据", test_export_data),
        # ("搜索接口", test_search_graph_rag),
        ("更新工种 ID", test_update_worker_id),
        ("删除工种关联", test_delete_worker),
        ("按 chunk_id 删除", test_delete_chunk),
        ("删除场景数据", test_delete_scene),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        print(f"\n{'='*60}")
        print(f"测试: {name}")
        print("=" * 60)
        
        try:
            test_func()
            passed += 1
            print(f"✓ {name} 测试通过")
        except AssertionError as e:
            failed += 1
            print(f"✗ {name} 测试失败: {e}")
        except Exception as e:
            failed += 1
            print(f"✗ {name} 测试异常: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 60)
    print(f"测试完成: {passed} 个通过, {failed} 个失败")
    print("=" * 60)
    
    return failed == 0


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
