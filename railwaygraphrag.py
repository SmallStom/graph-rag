import re
import math
import json
import asyncio
import aiohttp
from neo4j import GraphDatabase
import requests
from concurrent.futures import ThreadPoolExecutor
from config.relations_map import RELATIONS_MAP
from log_config import logger
from config.config_loader import configs
from typing import Optional
from contextlib import contextmanager



logger.info("程序启动")

# ================= 配置区域 =================
NEO4J_URI = configs["graph"].uri
NEO4J_AUTH = (configs["graph"].user, configs["graph"].password)
DEFAULT_SCENE = configs["retrieval"].default_scene

OLLAMA_URL = configs["model"].model_host
OLLAMA_MODEL = configs["model"].model_name


# ================= 1. 核心类定义 =================
class RailwayGraphRAG:
    CONSTRAINT_NAMES = ("case_id_scene_unique", "entity_name_scene_unique")
    INDEX_NAMES = (
        "entity_type_idx",
        "entity_scene_idx",
        "case_scene_idx",
        "case_worker_ids_idx",
        "fact_chunk_ids_idx",
        "entity_chunk_ids_idx",
        "entity_name_idx",
    )

    def __init__(self, uri, auth, init_schema=None):
        self.driver = GraphDatabase.driver(uri, auth=auth)
        self.vector_dim = configs["model"].embedding_dim
        self.relations_map = RELATIONS_MAP
        
        if init_schema is None:
            init_schema = configs["retrieval"].init_schema
        
        if init_schema:
            self._init_schema()

    def close(self):
        self.driver.close()

    def get_ollama_embedding(self, text):
        """同步获取embedding向量，兼容 ollama 与 openai 两种接口格式"""
        url = configs["model"].model_host
        model = configs["model"].model_name
        key = configs["model"].model_api_key
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        try:
            if configs["model"].model_type == "openai":
                # OpenAI / vLLM 格式
                payload = {"model": model, "input": text}
                response = requests.post(url, json=payload, headers=headers)
                response.raise_for_status()
                return response.json()["data"][0]["embedding"]

            # Ollama 格式
            payload = {"model": model, "prompt": text}
            response = requests.post(url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()["embedding"]
        except Exception as e:
            logger.error(f"获取向量出错: {text[:20]}...", exc_info=True)
            return [0.0] * self.vector_dim

    async def get_ollama_embedding_async(self, text, session=None, semaphore=None, max_retries=3, initial_retry_delay=1):
        """异步获取embedding向量，支持重试机制
        
        根据配置的model_type选择不同的实现：
        - ollama: 使用同步方法（包装成异步）
        - openai: 使用异步方法（支持并发和重试）
        
        Args:
            text: 输入文本
            session: aiohttp ClientSession 实例（如果为 None 则创建新会话）
            semaphore: 异步信号量用于控制并发
            max_retries: 最大重试次数（默认3次）
            initial_retry_delay: 初始重试延迟时间（默认1秒，每次重试加倍）
        
        Returns:
            list: embedding 向量
        """
        model_type = configs["model"].model_type
        
        # 如果是ollama，使用同步方法（包装成异步）
        if model_type == "ollama":
            # 在异步函数中调用同步方法，使用run_in_executor避免阻塞
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, self.get_ollama_embedding, text)
        
        # 如果是openai，使用异步方法
        url = configs["model"].model_host
        OLLAMA_MODEL = configs["model"].model_name
        key = configs["model"].model_api_key
        # OpenAI格式的payload
        payload = {"model": OLLAMA_MODEL, "input": text}
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        
        async def _do_request(attempt=0, current_retry_delay=initial_retry_delay):
            try:
                if session is None:
                    async with aiohttp.ClientSession() as new_session:
                        async with new_session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as response:
                            if response.status == 200:
                                data = await response.json()
                                return data["data"][0]["embedding"]  # OpenAI格式
                            elif response.status == 500:
                                # 服务器内部错误，可能是并发过高导致，尝试重试
                                if attempt < max_retries - 1:
                                    logger.warning(f"embedding服务器返回500错误，第{attempt+1}次重试，等待{current_retry_delay}秒... text: {text[:20]}...")
                                    await asyncio.sleep(current_retry_delay)
                                    return await _do_request(attempt + 1, current_retry_delay * 2)
                                else:
                                    logger.error(f"embedding服务器返回500错误，已重试{max_retries}次失败: {text[:20]}...")
                                    return [0.0] * self.vector_dim
                            else:
                                logger.error(f"异步获取向量出错: HTTP {response.status}, text: {text[:20]}...")
                                return [0.0] * self.vector_dim
                else:
                    async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as response:
                        if response.status == 200:  
                            data = await response.json()
                            return data["data"][0]["embedding"]  # OpenAI格式
                        elif response.status == 500:
                            # 服务器内部错误，可能是并发过高导致，尝试重试
                            if attempt < max_retries - 1:
                                logger.warning(f"embedding服务器返回500错误，第{attempt+1}次重试，等待{current_retry_delay}秒... text: {text[:20]}...")
                                await asyncio.sleep(current_retry_delay)
                                return await _do_request(attempt + 1, current_retry_delay * 2)
                            else:
                                logger.error(f"embedding服务器返回500错误，已重试{max_retries}次失败: {text[:20]}...")
                                return [0.0] * self.vector_dim
                        else:
                            logger.error(f"异步获取向量出错: HTTP {response.status}, text: {text[:20]}...")
                            return [0.0] * self.vector_dim
            except asyncio.TimeoutError:
                if attempt < max_retries - 1:
                    logger.warning(f"embedding请求超时，第{attempt+1}次重试，等待{current_retry_delay}秒... text: {text[:20]}...")
                    await asyncio.sleep(current_retry_delay)
                    return await _do_request(attempt + 1, current_retry_delay * 2)
                else:
                    logger.error(f"embedding请求超时，已重试{max_retries}次失败: {text[:20]}...")
                    return [0.0] * self.vector_dim
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"embedding请求异常，第{attempt+1}次重试，等待{current_retry_delay}秒... text: {text[:20]}... 错误: {str(e)}")
                    await asyncio.sleep(current_retry_delay)
                    return await _do_request(attempt + 1, current_retry_delay * 2)
                else:
                    logger.error(f"异步获取向量出错: {text[:20]}...", exc_info=True)
                    return [0.0] * self.vector_dim
        
        try:
            if semaphore:
                async with semaphore:
                    return await _do_request(0, initial_retry_delay)
            else:
                return await _do_request(0, initial_retry_delay)
        except Exception as e:
            logger.error(f"异步获取向量出错: {text[:20]}...", exc_info=True)
            return [0.0] * self.vector_dim

    async def batch_get_embeddings_async(self, texts, max_concurrent=5):
        """批量异步获取embedding向量，降低并发数避免服务器压力过大"""
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def limited_get_embedding(text):
            async with semaphore:
                return await self.get_ollama_embedding_async(text)
        
        tasks = [limited_get_embedding(text) for text in texts]
        embeddings = await asyncio.gather(*tasks)
        return embeddings

    def ensure_schema(self):
        """检查索引/约束是否齐全，缺失时自动初始化；已存在则跳过"""
        with self.driver.session() as session:
            constraint_names = {r["name"] for r in session.run("SHOW CONSTRAINTS").data()}
            index_names = {r["name"] for r in session.run("SHOW INDEXES").data()}

        missing = [name for name in self.CONSTRAINT_NAMES if name not in constraint_names]
        missing += [name for name in self.INDEX_NAMES if name not in index_names]

        if missing:
            logger.info(f"检测到缺失的索引/约束: {missing}，开始自动初始化 Schema...")
            self._init_schema()
            return True

        logger.info("图谱 Schema 已存在，跳过初始化")
        return False

    def _init_schema(self):
        logger.info("正在初始化数据库索引和复合约束 (场景隔离架构)...")
        with self.driver.session() as session:
            # 1. 复合唯一性约束
            constraints = [
                ("case_id_scene_unique", "FOR (c:Case) REQUIRE (c.id, c.scene) IS UNIQUE"),
                ("entity_name_scene_unique", "FOR (e:Entity) REQUIRE (e.name, e.scene) IS UNIQUE")
            ]
            
            for name, definition in constraints:
                session.run(f"DROP CONSTRAINT {name} IF EXISTS")
                try:
                    session.run(f"CREATE CONSTRAINT {name} {definition}")
                    logger.info(f"约束创建成功: {name}")
                except Exception as e:
                    logger.error(f"创建约束 {name} 失败: {e}")

            # 2. 普通索引
            indexes = [
                ("entity_type_idx", "FOR (e:Entity) ON (e.type)"),
                ("entity_scene_idx", "FOR (e:Entity) ON (e.scene)"),
                ("case_scene_idx", "FOR (c:Case) ON (c.scene)"),
                ("case_worker_ids_idx", "FOR (c:Case) ON (c.worker_ids)"),
                ("fact_chunk_ids_idx", "FOR (f:Fact) ON (f.chunk_ids)"),
                ("entity_chunk_ids_idx", "FOR (e:Entity) ON (e.chunk_ids)")
            ]
            for name, definition in indexes:
                session.run(f"DROP INDEX {name} IF EXISTS")
                session.run(f"CREATE INDEX {name} {definition}")

            # 3. 全文索引 (针对 Entity 名称)
            try:
                session.run("DROP INDEX entity_name_idx IF EXISTS")
                session.run("CREATE FULLTEXT INDEX entity_name_idx FOR (n:Entity) ON EACH [n.name]")
            except Exception as e:
                logger.error(f"创建全文索引失败: {e}")

            # 4. 向量索引
            # 4.1 Fact 向量索引
            try:
                session.run("DROP INDEX fact_embedding_idx IF EXISTS")
                session.run(f"""
                    CREATE VECTOR INDEX fact_embedding_idx
                    FOR (f:Fact) ON (f.embedding)
                    OPTIONS {{indexConfig: {{
                        `vector.dimensions`: {self.vector_dim},
                        `vector.similarity_function`: 'cosine'
                    }}}}
                """)
            except Exception as e:
                logger.error(f"创建向量索引失败: {e}")

            # 4.2 Case 向量索引
            try:
                session.run("DROP INDEX case_embedding_idx IF EXISTS")
                session.run(f"""
                    CREATE VECTOR INDEX case_embedding_idx
                    FOR (c:Case) ON (c.embedding)
                    OPTIONS {{indexConfig: {{
                        `vector.dimensions`: {self.vector_dim},
                        `vector.similarity_function`: 'cosine'
                    }}}}
                """)
            except Exception as e:
                logger.error(f"创建 Case 向量索引失败: {e}")

    def export_scene_data(self, scene: str, worker_id: Optional[int] = None):
        query = """
        MATCH (c:Case {scene: $scene})
        WHERE $wid IS NULL OR $wid IN c.worker_ids
        OPTIONAL MATCH (f:Fact)-[:BELONGS_TO]->(c)
        WHERE f.scene = $scene
        OPTIONAL MATCH (h:Entity {name: f.head, scene: $scene})
        OPTIONAL MATCH (t:Entity {name: f.tail, scene: $scene})
        RETURN c.id as case_id, c.name as name, c.worker_ids as worker_ids, c.scene as scene,
            collect({
                head: f.head, head_type: coalesce(h.type, 'Entity'),
                relation: f.relation,
                tail: f.tail, tail_type: coalesce(t.type, 'Entity'),
                chunk_ids: f.chunk_ids
            }) as triples
        """
        with self.driver.session() as session:
            result = session.run(query, scene=scene, wid=worker_id)
            result = [dict(record) for record in result]
            if worker_id:
                for item in result:
                    item["worker_ids"] = [worker_id]
            return result


    def update_worker_id_by_scene(self, old_id: int, new_id: int, scene: str):
        """
        在指定场景下，全局更新所有 Case 的 worker_id。
        逻辑：匹配属于该 scene 且包含 old_id 的 Case，将 worker_ids 列表中的 old_id 替换为 new_id。
        """
        query = """
        // 1. 精确匹配该场景下包含旧工种 ID 的 Case
        // 现在的架构中 scene 是单一值属性，直接在花括号中匹配效率更高
        MATCH (c:Case {scene: $scene})
        WHERE $old_id IN c.worker_ids
        
        // 2. 准备新的工种列表：
        // 先过滤掉旧的 ID (old_id)
        WITH c, [x IN c.worker_ids WHERE x <> $old_id] AS filtered_ids
        
        // 3. 执行更新：
        // 如果新 ID (new_id) 不在列表中，则添加进去；如果已存在则直接使用过滤后的列表（去重）
        SET c.worker_ids = CASE 
            WHEN $new_id IN filtered_ids THEN filtered_ids 
            ELSE filtered_ids + $new_id 
        END,
        c.updated_at = datetime()
        
        // 4. 返回受影响的节点数量
        RETURN count(c) as updated_count
        """
        
        with self.driver.session() as session:
            result = session.run(query, old_id=old_id, new_id=new_id, scene=scene)
            record = result.single()
            updated_count = record["updated_count"] if record else 0
            logger.info(f"场景 [{scene}] 下的工种更新完成：{old_id} -> {new_id}，共影响 {updated_count} 个 Case。")
            return updated_count

    def update_worker_id_and_case_name(self, scene, case_id, case_name, worker_ids):
        query = """
        // 1. 匹配特定场景下的 Case
        MATCH (c:Case {id: $case_id, scene: $scene})
        
        // 2. 更新 Case 名称和工种列表
        SET c.name = $case_name, c.worker_ids = $worker_ids, c.updated_at = datetime()
        
        // 3. 返回受影响的节点数量
        RETURN count(c) as updated_count
        """
        
        with self.driver.session() as session:
            result = session.run(query, scene=scene, case_id=case_id, case_name=case_name, worker_ids=worker_ids)
            record = result.single()
            updated_count = record["updated_count"] if record else 0
            return updated_count


    def delete_worker_id_and_cleanup(self, worker_id, scene):
        
        query = """
        // 1. 匹配特定场景下包含该工种的 Case
        MATCH (c:Case {scene: $scene}) 
        WHERE $wid IN c.worker_ids
        
        // 2. 更新工种列表：移除指定的 worker_id
        SET c.worker_ids = [w IN c.worker_ids WHERE w <> $wid]
        
        // 3. 筛选出工种列表已空的 Case
        WITH c WHERE size(c.worker_ids) = 0
        
        // 4. 打包待删除的 Case 信息
        // 使用 collect(DISTINCT ...) 确保节点不重复
        WITH collect(c) AS target_nodes, collect(c.id) AS target_ids, $scene AS scene_val
        
        // 5. 子查询：删除属于这些 Case 的 Fact 节点
        // 显式导入 target_ids 和 scene_val
        CALL (target_ids, scene_val) {
            UNWIND target_ids AS tid
            MATCH (f:Fact {case_id: tid, scene: scene_val})
            DETACH DELETE f
        }
        
        // 6. 子查询：删除 Case 节点本身
        CALL (target_nodes) {
            UNWIND target_nodes AS n
            DETACH DELETE n
        }
        
        // 7. 清理“孤儿”实体
        // 优化逻辑：如果实体在该场景下不再连接到任何 Case 或 Fact，则视为孤儿
        // 即使实体之间有关系，只要它们脱离了业务主线(Case/Fact)，也一并删除
        CALL (scene_val) {
            MATCH (e:Entity {scene: scene_val})
            WHERE NOT (e)--(:Case) AND NOT (e)--(:Fact)
            DETACH DELETE e
        }
        
        // 8. 返回删除的 Case 数量
        RETURN size(target_nodes) as deleted_count
        """
        
        with self.driver.session() as session:
            result = session.run(query, wid=worker_id, scene=scene)
            record = result.single()
            num = record["deleted_count"] if record else 0
            if num > 0:
                logger.info(f"清理任务完成。工种:{worker_id} 已移除，且场景:{scene} 下的 {num} 个 Case 已空并彻底清理。")
            else:
                logger.info(f"工种:{worker_id} 已移除，场景:{scene} 下的 Case 仍有其他工种保留。")


    def remove_worker_from_case_and_cleanup(self, case_id, worker_id, scene):
        """
        从指定 Case 中移除一个 worker_id。
        如果移除后该 Case 的 worker_ids 为空，则删除该 Case 及其所属场景的所有关联数据。
        """
        
        query = """
        // 1. 定位该场景下的 Case 节点
        MATCH (c:Case {id: $cid, scene: $scene})
        WHERE $wid IN c.worker_ids
        
        // 2. 从列表中移除指定的 worker_id
        SET c.worker_ids = [x IN c.worker_ids WHERE x <> $wid]
        
        // 3. 判断：如果 worker_ids 变为空，则触发彻底删除逻辑
        WITH c, size(c.worker_ids) AS remaining_count
        WHERE remaining_count = 0
        
        // 4. 子查询：删除该场景下该 Case 关联的所有 Fact 节点
        CALL (c) {
            MATCH (f:Fact {case_id: c.id, scene: c.scene})
            DETACH DELETE f
        }
        
        // 5. 记录需要删除的属性（用于返回）
        // WITH c
        
        // 6. 删除 Case 节点本身（DETACH 会自动切断与 Entity 的关系或 BELONGS_TO 关系）
        DETACH DELETE c
        
        // 7. 独立子查询：清理该场景下的孤儿实体 (Entity)
        // 仅清理属于该场景且没有关系的实体
        WITH 1 as dummy
        CALL {
            MATCH (e:Entity {scene: $scene})
            WHERE NOT (e)-[]-() 
            DETACH DELETE e
        }
        
        RETURN count(dummy) as deleted_count
        """
        
        with self.driver.session() as session:
            result = session.run(query, cid=case_id, wid=worker_id, scene=scene)
            record = result.single()
            # 如果能查到记录说明触发了删除逻辑
            deleted_num = record["deleted_count"] if record else 0
            
            if deleted_num > 0:
                logger.info(f"Case {case_id} 在场景 {scene} 下的工种已清空，已物理删除该场景数据。")
            else:
                # 检查是否只是移除了工种但节点还在，或者根本没匹配到
                logger.info(f"已尝试从场景 {scene} 的 Case {case_id} 中移除工种 {worker_id}。")



    # ================= 2. 数据导入逻辑 (关键修改点) =================
    def ingest_data(self, data_list, scene=DEFAULT_SCENE):
        """
        支持多工种、多场景的增量导入
        """
        logger.info(f"开始导入 {len(data_list)} 条数据 (场景: {scene})...")
        empty_cases = [c.get('case_id') for c in data_list if not c.get('triples')]
        if empty_cases:
            logger.warning(
                f"{len(empty_cases)} 个 Case 没有有效三元组，只会写入 Case 节点: {empty_cases[:10]}"
            )
        with self.driver.session() as session:
            for case in data_list:
                # 为 case_name 生成向量
                case_name = case.get('name', '')
                case_embedding = self.get_ollama_embedding(case_name)
                
                processed_triples = []
                for t in case.get('triples', []):
                    rel_name = self.relations_map.get(t['relation'], t['relation'])
                    text_repr = f"{t['head']} {rel_name} {t['tail']}"
                    vector = self.get_ollama_embedding(text_repr)
                    processed_triples.append({
                        "head": t['head'], "head_type": t['head_type'],
                        "tail": t['tail'], "tail_type": t['tail_type'],
                        "relation": t['relation'],
                        "text": text_repr,
                        "vector": vector,
                        "chunk_ids": t.get('chunk_ids', [])
                    })
                session.execute_write(self._ingest_tx_logic, case, processed_triples, scene, case_embedding)
        logger.info("导入完成。")

    async def ingest_data_async(self, data_list, scene=DEFAULT_SCENE, max_concurrent=5):
        """
        异步版本的数据导入
        
        根据配置的model_type选择不同的实现：
        - ollama: 直接使用同步方法ingest_data（包装成异步）
        - openai: 使用异步批量embedding方法
        
        Args:
            data_list: 数据列表
            scene: 场景名称
            max_concurrent: 最大并发embedding调用数（仅对openai有效）
        
        Returns:
            None
        """
        model_type = configs["model"].model_type
        
        # 如果是ollama，直接使用同步方法（包装成异步）
        if model_type == "ollama":
            # 在异步函数中调用同步方法，使用run_in_executor避免阻塞
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self.ingest_data, data_list, scene)
            return
        
        # 如果是openai，使用异步批量embedding方法
        logger.info(f"开始异步导入 {len(data_list)} 条数据 (场景: {scene})...")
        
        # 1. 先批量收集所有需要生成embedding的文本
        texts_to_embed = []
        text_mapping = []  # 记录每个文本对应的case和三元组索引
        
        for case_idx, case in enumerate(data_list):
            # 收集case_name
            case_name = case.get('name', '')
            texts_to_embed.append(case_name)
            text_mapping.append(('case', case_idx, None))
            
            # 收集所有三元组的文本
            for triple_idx, t in enumerate(case.get('triples', [])):
                rel_name = self.relations_map.get(t['relation'], t['relation'])
                text_repr = f"{t['head']} {rel_name} {t['tail']}"
                texts_to_embed.append(text_repr)
                text_mapping.append(('triple', case_idx, triple_idx))
        
        # 2. 批量异步获取所有embedding
        logger.info(f"批量获取 {len(texts_to_embed)} 个embedding向量...")
        embeddings = await self.batch_get_embeddings_async(texts_to_embed, max_concurrent=max_concurrent)
        
        # 3. 将embedding结果分配回对应的case和三元组
        processed_data = []
        embedding_idx = 0
        
        for case_idx, case in enumerate(data_list):
            # 获取case_name的embedding
            case_embedding = embeddings[embedding_idx]
            embedding_idx += 1
            
            processed_triples = []
            for triple_idx, t in enumerate(case.get('triples', [])):
                # 获取三元组的embedding
                triple_embedding = embeddings[embedding_idx]
                embedding_idx += 1
                
                rel_name = self.relations_map.get(t['relation'], t['relation'])
                text_repr = f"{t['head']} {rel_name} {t['tail']}"
                
                processed_triples.append({
                    "head": t['head'], "head_type": t['head_type'],
                    "tail": t['tail'], "tail_type": t['tail_type'],
                    "relation": t['relation'],
                    "text": text_repr,
                    "vector": triple_embedding,
                    "chunk_ids": t.get('chunk_ids', [])
                })
            
            processed_data.append({
                'case': case,
                'triples': processed_triples,
                'case_embedding': case_embedding
            })
        
        # 4. 执行数据库写入（分批写入，避免死锁和事务超时）
        empty_cases = [item['case'].get('case_id') for item in processed_data if not item['triples']]
        if empty_cases:
            logger.warning(
                f"{len(empty_cases)} 个 Case 没有有效三元组，只会写入 Case 节点: {empty_cases[:10]}"
            )
        logger.info("开始分批写入数据库...")
        
        # 将数据分成多个批次，每个批次写入一个事务
        batch_size = 20  # 每个批次包含20个case
        total_batches = (len(processed_data) + batch_size - 1) // batch_size
        
        for batch_idx in range(total_batches):
            start_idx = batch_idx * batch_size
            end_idx = min(start_idx + batch_size, len(processed_data))
            batch_data = processed_data[start_idx:end_idx]
            
            logger.info(f"正在写入第 {batch_idx + 1}/{total_batches} 批次，包含 {len(batch_data)} 个case...")
            
            # 每个批次写入一个事务，避免死锁
            with self.driver.session() as session:
                for item in batch_data:
                    session.execute_write(
                        self._ingest_tx_logic, 
                        item['case'], 
                        item['triples'], 
                        scene, 
                        item['case_embedding']
                    )
        
        logger.info(f"异步导入完成。共写入 {len(processed_data)} 个case，分 {total_batches} 个批次。")

    def _ingest_tx_logic(self, tx, case_data, triples, scene, case_embedding):
        # 获取传入的 worker_ids (确保是列表)
        wids = case_data.get('worker_ids', [])
        if isinstance(wids, (int, str)): wids = [wids]

        # 1. MERGE Case (id + scene)
        tx.run("""
            MERGE (c:Case {id: $cid, scene: $scene})
            ON CREATE SET 
                c.name = $cname, 
                c.created_at = datetime(),
                c.worker_ids = $wids,
                c.embedding = $embedding
            ON MATCH SET 
                c.name = $cname, 
                c.updated_at = datetime(),
                c.worker_ids = REDUCE(s = coalesce(c.worker_ids, []), x IN $wids | 
                                CASE WHEN x IN s THEN s ELSE s + x END),
                c.embedding = $embedding
        """, cid=case_data['case_id'], cname=case_data['name'], scene=scene, wids=wids, embedding=case_embedding)

        for item in triples:
            rel_type = item['relation']
            cql = f"""
            MATCH (c:Case {{id: $cid, scene: $scene}})
            
            // 2. 处理实体 (name + scene)
            MERGE (h:Entity {{name: $h_name, scene: $scene}}) 
            ON CREATE SET h.type = $h_type, h.chunk_ids = $chunk_ids
            ON MATCH SET h.chunk_ids = REDUCE(s=coalesce(h.chunk_ids,[]), x IN $chunk_ids | CASE WHEN x IN s THEN s ELSE s+x END)
            
            MERGE (t:Entity {{name: $t_name, scene: $scene}}) 
            ON CREATE SET t.type = $t_type, t.chunk_ids = $chunk_ids
            ON MATCH SET t.chunk_ids = REDUCE(s=coalesce(t.chunk_ids,[]), x IN $chunk_ids | CASE WHEN x IN s THEN s ELSE s+x END)
            
            // 3. 处理关系 (带 scene 标识，并记录所属的 Case ID 列表)
            MERGE (h)-[r:{rel_type}]->(t)
            ON CREATE SET 
                r.scene = $scene,
                r.source_cases = [$cid], 
                r.chunk_ids = $chunk_ids
            ON MATCH SET 
                r.source_cases = CASE WHEN $cid IN r.source_cases THEN r.source_cases ELSE r.source_cases + $cid END,
                r.chunk_ids = REDUCE(s=coalesce(r.chunk_ids,[]), x IN $chunk_ids | CASE WHEN x IN s THEN s ELSE s+x END)

            // 4. 处理 Fact (向量节点)
            MERGE (f:Fact {{
                case_id: $cid, head: $h_name, relation: $rel_attr, tail: $t_name, scene: $scene
            }})
            ON CREATE SET f.text = $text, f.embedding = $vector, f.chunk_ids = $chunk_ids
            ON MATCH SET f.embedding = $vector, f.chunk_ids = REDUCE(s=coalesce(f.chunk_ids,[]), x IN $chunk_ids | CASE WHEN x IN s THEN s ELSE s+x END)
                
            MERGE (f)-[:BELONGS_TO]->(c)
            """
            tx.run(cql, 
                cid=case_data['case_id'], h_name=item['head'], h_type=item['head_type'],
                t_name=item['tail'], t_type=item['tail_type'],
                rel_attr=item['relation'], text=item['text'], vector=item['vector'],
                scene=scene, chunk_ids=item['chunk_ids']
            )


    def delete_by_chunk_id(self, chunk_id): 
        # 1. 更新并删除节点
        with self.driver.session() as session:
            session.run("""
            MATCH (n) WHERE $cid IN n.chunk_ids
            SET n.chunk_ids = [x IN n.chunk_ids WHERE x <> $cid]
            WITH n WHERE size(n.chunk_ids) = 0
            DETACH DELETE n
        """, cid=chunk_id)

        # 2. 更新并删除关系
        with self.driver.session() as session:
            session.run("""
            MATCH ()-[r]->() 
            WHERE $cid IN r.chunk_ids
            SET r.chunk_ids = [x IN r.chunk_ids WHERE x <> $cid]
            WITH r WHERE size(r.chunk_ids) = 0
            DELETE r
        """, cid=chunk_id)


    def delete_data_by_scene(self, scene=DEFAULT_SCENE):
        """
        删除指定场景的所有数据（Case, Entity, Fact, Relations）
        
        处理逻辑：
        1. 删除所有带有该scene属性的Fact节点
        2. 删除所有带有该scene属性的Case节点
        3. 删除所有带有该scene属性的关系
        4. 删除所有带有该scene属性的Entity节点（孤儿实体）
        
        注意：由于Entity和关系都是按scene隔离的，所以可以直接删除
        """
        logger.warning(f"正在删除场景 [{scene}] 的所有相关数据（Case, Entity, Fact, Relations）...")
        
        with self.driver.session() as session:
            # 1. 删除所有带有该scene属性的Fact节点
            logger.info(f"步骤1: 删除场景 [{scene}] 的所有Fact节点...")
            result1 = session.run("""
                MATCH (f:Fact {scene: $scene})
                DETACH DELETE f
                RETURN count(*) as deleted_facts
            """, scene=scene)
            record1 = result1.single()
            deleted_facts = record1["deleted_facts"] if record1 else 0
            logger.info(f"已删除 {deleted_facts} 个Fact节点")
            
            # 2. 删除所有带有该scene属性的Case节点
            logger.info(f"步骤2: 删除场景 [{scene}] 的所有Case节点...")
            result2 = session.run("""
                MATCH (c:Case {scene: $scene})
                DETACH DELETE c
                RETURN count(*) as deleted_cases
            """, scene=scene)
            record2 = result2.single()
            deleted_cases = record2["deleted_cases"] if record2 else 0
            logger.info(f"已删除 {deleted_cases} 个Case节点")
            
            # 3. 删除所有带有该scene属性的关系
            logger.info(f"步骤3: 删除场景 [{scene}] 的所有关系...")
            result3 = session.run("""
                MATCH ()-[r]->() 
                WHERE r.scene = $scene
                DELETE r
                RETURN count(*) as deleted_relations
            """, scene=scene)
            record3 = result3.single()
            deleted_relations = record3["deleted_relations"] if record3 else 0
            logger.info(f"已删除 {deleted_relations} 个关系")
            
            # 4. 删除所有带有该scene属性的Entity节点（孤儿实体）
            logger.info(f"步骤4: 删除场景 [{scene}] 的所有Entity节点...")
            result4 = session.run("""
                MATCH (e:Entity {scene: $scene})
                DETACH DELETE e
                RETURN count(*) as deleted_entities
            """, scene=scene)
            record4 = result4.single()
            deleted_entities = record4["deleted_entities"] if record4 else 0
            logger.info(f"已删除 {deleted_entities} 个Entity节点")
            
            logger.info(f"场景 [{scene}] 删除完成。总计删除: {deleted_facts} 个Fact, {deleted_cases} 个Case, {deleted_relations} 个关系, {deleted_entities} 个Entity")
            
            return {
                "deleted_facts": deleted_facts,
                "deleted_cases": deleted_cases,
                "deleted_relations": deleted_relations,
                "deleted_entities": deleted_entities
            }



    def delete_all_graph(self):
        """
        删除图谱中所有节点和关系
        """
        logger.warning("正在物理删除图谱中所有节点和关系")
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")

    def delete_case_and_cleanup(self, scene, case_id):
        """
        删除指定场景下的某个Case及其关联数据，并清理孤儿节点
        
        处理逻辑：
        1. 删除该Case下的所有Fact节点
        2. 更新关系的source_cases列表，移除该case_id
        3. 如果关系的source_cases变空，则删除该关系
        4. 删除Case节点本身
        5. 清理孤儿实体（在该场景下，没有任何关系的实体）
        """
        logger.info(f"开始删除场景 [{scene}] 下的 Case [{case_id}]...")
        
        with self.driver.session() as session:
            # 步骤1-4：删除Case及其关联数据
            query1 = """
            // 1. 匹配目标Case节点
            MATCH (c:Case {id: $cid, scene: $scene})
            
            // 2. 删除该Case下的所有Fact节点
            CALL (c) {
                WITH c
                MATCH (f:Fact {case_id: c.id, scene: c.scene})
                DETACH DELETE f
            }
            
            // 3. 更新关系的source_cases列表，移除该case_id
            // 如果source_cases变空，则删除该关系
            CALL (c) {
                WITH c
                MATCH ()-[r]->()
                WHERE r.scene = $scene AND $cid IN r.source_cases
                SET r.source_cases = [x IN r.source_cases WHERE x <> $cid]
                WITH r WHERE size(r.source_cases) = 0
                DELETE r
            }
            
            // 4. 删除Case节点本身
            DETACH DELETE c
            
            RETURN count(*) as deleted_count
            """
            
            result1 = session.run(query1, cid=case_id, scene=scene)
            record1 = result1.single()
            deleted = record1["deleted_count"] > 0 if record1 else False
            
            # 步骤5：清理孤儿实体（在该场景下，没有任何关系的实体）
            # 实体只通过关系与业务数据关联，如果所有连接的关系都被删除，则实体也应该被删除
            query2 = """
            MATCH (e:Entity {scene: $scene})
            WHERE NOT (e)-[]->() AND NOT (e)<-[]-()
            DETACH DELETE e
            """
            session.run(query2, scene=scene)
            
            if deleted:
                logger.info(f"场景 [{scene}] 下的 Case [{case_id}] 已成功删除并清理相关数据。")
                return True
            else:
                logger.warning(f"场景 [{scene}] 下的 Case [{case_id}] 未找到或删除失败。")
                return False



    def search_by_embedding(self, query_text, top_k=3, scene=DEFAULT_SCENE, worker_id=None):
        query_vec = self.get_ollama_embedding(query_text)
        
        # 修改点：增加对 Case 节点的连接和 worker_id 过滤
        cql = """
        CALL db.index.vector.queryNodes('fact_embedding_idx', $k, $vec)
        YIELD node, score
        MATCH (node)-[:BELONGS_TO]->(c:Case)
        WHERE $scene = node.scene
        AND c.scene = $scene
        AND ($wid IS NULL OR $wid IN c.worker_ids)
        AND score > $threshold
        RETURN node.text as content, node.case_id as case_id, score, c.name as case_name
        """
        
        results = []
        with self.driver.session() as session:
            # 增加 k 值以防过滤后结果太少
            multiplier = configs["retrieval"].retrieval_multiplier
            records = session.run(cql, k=top_k * multiplier, vec=query_vec, scene=scene, wid=worker_id, threshold=configs["retrieval"].fact_vector_threshold)
            # filter_ids = set()
            for rec in records:
                # if rec["case_id"] in filter_ids: continue
                results.append({
                    "case_id": rec["case_id"], 
                    "score": rec["score"], 
                    "content": rec["content"], 
                    "case_name": rec['case_name']
                })
                # filter_ids.add(rec["case_id"])

        return results[:top_k]
            

    def search_by_case_embedding(self, query_text, top_k=3, scene=DEFAULT_SCENE, worker_id=None):
        """
        基于 Case 名称向量的相似度搜索
        通过 case_embedding_idx 索引检索与 query_text 最相似的 Case
        """
        query_vec = self.get_ollama_embedding(query_text)
        
        cql = """
        CALL db.index.vector.queryNodes('case_embedding_idx', $k, $vec)
        YIELD node, score
        WHERE node.scene = $scene
        AND ($wid IS NULL OR $wid IN node.worker_ids)
        AND score > $threshold
        RETURN node.id as case_id, node.name as case_name, score
        """
        
        results = []
        with self.driver.session() as session:
            multiplier = configs["retrieval"].retrieval_multiplier
            records = session.run(cql, k=top_k * multiplier, vec=query_vec, scene=scene, wid=worker_id, threshold=configs["retrieval"].case_vector_threshold)
            for rec in records:
                results.append({
                    "case_id": rec["case_id"],
                    "case_name": rec["case_name"],
                    "content": rec["case_name"],
                    "score": rec["score"]
                })

        return results[:top_k]
            

    def search_by_exact_triple(self, extracted_triples: list, scene=DEFAULT_SCENE, worker_id=None):
        """
        精确查询匹配三元组的 Fact 节点
        查找与传入三元组（head, relation, tail）完全一致的 Fact，并关联 Case 返回
        
        Args:
            triple: 三元组字典，包含 head, relation, tail
            scene: 场景过滤
            worker_id: 工种ID过滤
        
        Returns:
            list: 匹配的 Fact 列表，包含关联的 Case 信息
        """

        results = []
        for triple in extracted_triples:
            head = triple.get('head', '').strip()
            relation = triple.get('relation', '').strip()
            tail = triple.get('tail', '').strip()
            
            if not all([head, relation, tail]):
                logger.warning("精确三元组查询参数不完整")
                return []
            
            cql = """
            MATCH (f:Fact {head: $head, relation: $relation, tail: $tail, scene: $scene})
            MATCH (f)-[:BELONGS_TO]->(c:Case {scene: $scene})
            WHERE ($wid IS NULL OR $wid IN c.worker_ids)
            RETURN f.text as content, f.case_id as case_id, 
                c.name as case_name
            """
            
            with self.driver.session() as session:
                records = session.run(cql, head=head, relation=relation, tail=tail, scene=scene, wid=worker_id)
                for rec in records:
                    results.append({
                        "case_id": rec["case_id"],
                        "case_name": rec["case_name"],
                        "content": rec["content"],
                        "score": 1.0
                    })
        
        return results
            

    # ================= 4. 搜索逻辑 (兼容性微调) =================

    def search_by_graph_structure(self, extracted_triples, top_k=5, scene=DEFAULT_SCENE, worker_id=None):
        results = []
        if not extracted_triples: return results
        
        with self.driver.session() as session:
            case_scores = {}
            for triple in extracted_triples:
                h_safe = self._escape_lucene_text(triple.get('head', ''))
                t_safe = self._escape_lucene_text(triple.get('tail', ''))
                if not h_safe or not t_safe: continue
                
                cql = """
                CALL db.index.fulltext.queryNodes("entity_name_idx", $h_txt) YIELD node as hNode, score as hScore
                WHERE $scene = hNode.scene
                WITH hNode, hScore, count { (hNode)--() } as hDegree
                
                CALL db.index.fulltext.queryNodes("entity_name_idx", $t_txt) YIELD node as tNode, score as tScore
                WHERE $scene = tNode.scene
                WITH hNode, hScore, hDegree, tNode, tScore, count { (tNode)--() } as tDegree
                
                MATCH (hNode)-[r]-(tNode)
                WHERE r.source_cases IS NOT NULL AND $scene = r.scene
                
                // 修改点：在此处关联 Case 并过滤工种
                UNWIND r.source_cases AS sc_id
                MATCH (c:Case {id: sc_id, scene: $scene})
                WHERE ($wid IS NULL OR $wid IN c.worker_ids)
                
                RETURN 
                    c.id as cid, c.name as cname,
                    hNode.name as h_name, tNode.name as t_name,
                    type(r) as rel_type,
                    (hScore + tScore) * (1.0 / exp(log(hDegree + tDegree + 2) * $idf_factor)) as final_score
                LIMIT 20
                """

                records = session.run(cql, h_txt=h_safe, t_txt=t_safe, scene=scene, wid=worker_id, idf_factor=configs["retrieval"].idf_penalty_factor)
                for r in records:
                    cid = r['cid']
                    if cid not in case_scores:
                        case_scores[cid] = {'score': 0, 'evidence': set(), 'name': r['cname']}
                    case_scores[cid]['score'] += r['final_score']
                    case_scores[cid]['evidence'].add(f"{r['h_name']} {self.relations_map.get(r['rel_type'], r['rel_type'])} {r['t_name']}")

            sorted_cases = sorted(case_scores.items(), key=lambda x: x[1]['score'], reverse=True)[:top_k]
            for cid, info in sorted_cases:
                results.append({
                    "type": "Graph", "score": info['score'], "case_id": cid,
                    "case_name": info['name'], "content": list(info['evidence'])
                })
        return results



    def _escape_lucene_text(self, text):
        if not text: return ""
        return re.sub(r'([\+\-\&\|\!\(\)\{\}\[\]\^\"\~\*\?\:\\\/])', r'\\\1', str(text))


    def _normalize_scores(self, results_list):
        """
        辅助函数：将一组结果的分数归一化到 0-1 之间。
        """
        if not results_list:
            return []
        
        # 找出当前批次的最大分和最小分
        max_score = max([r['score'] for r in results_list])
        
        # 如果最大分是0，避免除以0
        if max_score == 0:
            return results_list
            
        # 归一化处理
        for r in results_list:
            # 简单归一化: Score / Max_Score
            # 也可以用 (x - min) / (max - min)
            r['normalized_score'] = r['score'] / max_score
            
        return results_list


    def search_by_entity_coverage(self, extracted_triples, top_k=10, scene=DEFAULT_SCENE, worker_id=None):
        results = []
        if not extracted_triples:
            return results

        # 1. 提取实体
        query_entities = set()
        for t in extracted_triples:
            h = t.get('head', '').strip()
            t_val = t.get('tail', '').strip()
            # 过滤掉单字，但保留关键词
            min_len = configs["retrieval"].min_entity_length
            if len(h) >= min_len: query_entities.add(h)
            if len(t_val) >= min_len: query_entities.add(t_val)
        
        # 【重要】高频实体过滤：铁路场景中某些实体（如"司机"）几乎每条query都会出现
        # 如果不过滤，会导致所有Case都命中这些实体，降低区分度，掩盖其他重要实体信息
        # 支持配置化过滤多个高频实体
        high_freq_entities = configs["retrieval"].high_frequency_entities.split(",")
        for entity in high_freq_entities:
            query_entities.discard(entity.strip()) 
        
        if not query_entities:
            return []
        
        entity_list = list(query_entities)
        
        # 2. Cypher 查询
        cql = """
        UNWIND $e_list as q_word
        MATCH (e:Entity) WHERE e.name CONTAINS q_word AND $scene = e.scene
        MATCH (e)-[r]-(neighbor:Entity)
        WHERE r.source_cases IS NOT NULL AND $scene = r.scene
        
        // 修改点：匹配 Case 并过滤
        UNWIND r.source_cases AS sc_id
        MATCH (c:Case {id: sc_id, scene: $scene})
        WHERE ($wid IS NULL OR $wid IN c.worker_ids)
        
        WITH c, collect(DISTINCT q_word) as hit_words
        
        // 统计规模时也要注意过滤
        MATCH (f:Fact)-[:BELONGS_TO]->(c) WHERE f.scene = $scene
        
        WITH c, hit_words, count(DISTINCT f) as total_triples_count
        RETURN c.id as cid, c.name as cname, hit_words, size(hit_words) as hit_count, total_triples_count
        ORDER BY hit_count DESC LIMIT 20
        """
        
        with self.driver.session() as session:
            try:
                records = session.run(cql, e_list=entity_list, scene=scene, wid=worker_id)
                
                for r in records:
                    total = r['total_triples_count']
                    
                    # === 长度惩罚公式 (BM25思想) ===
                    # Case 越大 (total 越大)，分母越大，得分越低
                    # +1 是为了防止 total=0 (虽然不太可能) 和 log(1)=0
                    # 使用配置化的惩罚系数，避免过度惩罚
                    penalty = pow(math.log(total + 1), configs["retrieval"].size_penalty_factor)
                    
                    # 防止惩罚过大导致负分或极小，可以加个底数
                    adjusted_score = (r['hit_count'] / max(1.0, penalty)) * 100
                    
                    results.append({
                        "type": "Coverage",
                        "case_id": r['cid'],
                        "case_name": r['cname'],
                        "score": adjusted_score, 
                        "reasoning": [f"命中: {len(r['hit_words'])}词 ({', '.join(r['hit_words'])}), 规模: {total}"]
                    })
                    
            except Exception as e:
                logger.error(f"[错误] Coverage Search", exc_info=True)
            
        return results[:top_k]


    def hybrid_search_with_voting(self, query_text, extracted_triples, top_k=configs["retrieval"].top_k, scene=DEFAULT_SCENE, worker_id=None):
        logger.info(f"正在处理：{query_text} (工种过滤: {worker_id})")
        all_candidates = []


        # 这一路非常准，给予高权重
        # logger.info("执行三元组覆盖率召回...")
        fact_results = self.search_by_exact_triple(extracted_triples, scene=scene, worker_id=worker_id)
        fact_results = self._normalize_scores(fact_results)
        # logger.info(f"实体召回结果：{fact_results}")
        for r in fact_results:
            r['normalized_score'] *= configs["retrieval"].entity_fact_threshold # 权重放大 3 倍！
            r['source'] = 'FactEntityCoverage'
            all_candidates.append(r)



        # logger.info("执行实体覆盖率召回...")
        multiplier = configs["retrieval"].retrieval_multiplier
        coverage_results = self.search_by_entity_coverage(extracted_triples, top_k=top_k*multiplier, scene=scene, worker_id=worker_id)
        coverage_results = self._normalize_scores(coverage_results)
        # logger.info(f"实体召回结果：{coverage_results}")
        for r in coverage_results:
            r['normalized_score'] *= configs["retrieval"].entity_threshold # 权重放大 1.8 倍！
            r['source'] = 'EntityCoverage'
            all_candidates.append(r)

        # --- A. 图谱路 (Graph) ---
        # 已经在 search_by_graph_structure 内部做了 IDF 降权
        # logger.info("执行图谱召回...")
        multiplier = configs["retrieval"].retrieval_multiplier
        graph_results = self.search_by_graph_structure(extracted_triples, top_k=top_k*multiplier, scene=scene, worker_id=worker_id)
        graph_results = self._normalize_scores(graph_results)
        # logger.info(f"图谱召回结果：{graph_results}")
        for r in graph_results:
            r['source'] = 'Graph'
            # 图谱路的可信度通常比向量高，给予更高权重
            r['normalized_score'] *= configs["retrieval"].graph_threshold # 权重放大 1.5 倍！
            all_candidates.append(r)

        # --- B. 原始文本向量路 (Raw Vector) ---
        # 增加阈值过滤：score > 0.75 (根据实际模型调整，太低的分数通常是噪音)
        # logger.info("2. 执行向量召回...")
        multiplier = configs["retrieval"].retrieval_multiplier
        # raw_vec = self.get_ollama_embedding(query_text)
        raw_temp = self.search_by_case_embedding(query_text, top_k=top_k*multiplier, scene=scene, worker_id=worker_id)
            
        raw_temp = self._normalize_scores(raw_temp)
        # logger.info(f"向量召回结果：{raw_temp}")
        for r in raw_temp:
            r['source'] = 'RawText'
            r['type'] = "Vector"
            all_candidates.append(r)

        # --- C. 三元组向量路 (Triples Vector) ---
        # logger.info("3. 执行三元组召回...")
        multiplier = configs["retrieval"].retrieval_multiplier
        if extracted_triples:
            for idx, t in enumerate(extracted_triples):
                head, rel, tail = t.get('head',''), t.get('relation',''), t.get('tail','')
                if not (head and rel and tail): continue
                
                # 跳过太短或无效的词
                if len(head) < 2 and len(tail) < 2: continue

                # 构造语义文本并获取向量
                t_text = f"{head} {self.relations_map.get(rel, rel)} {tail}"
                # t_vec = self.get_ollama_embedding(t_text)
                t_temp = self.search_by_embedding(t_text, top_k=top_k*multiplier, scene=scene, worker_id=worker_id)
                    
                # 归一化并打标签
                t_temp = self._normalize_scores(t_temp)
                # logger.info(f"三元组 {idx} ({t_text}) 召回结果数：{len(t_temp)}")
                
                for r in t_temp:
                    r['source'] = f'Triple_{idx}'
                    r['type'] = "TripleVector"
                    all_candidates.append(r)

        # ---------------- 2. 投票聚合 (Aggregation) ----------------
        case_stats = {}

        for item in all_candidates:
            cid = item['case_id']
            score = item.get('normalized_score', 0)
            
            if cid not in case_stats:
                case_stats[cid] = {
                    'vote_count': 0,
                    'total_score': 0.0,
                    'sources': set(),
                    'contents': set(),
                    'case_name': item.get('case_name', '')
                }
            
            case_stats[cid]['vote_count'] += 1
            case_stats[cid]['total_score'] += score
            case_stats[cid]['sources'].add(item['source'])
            
            # 尽力补全 case_name
            if not case_stats[cid]['case_name'] and 'case_name' in item:
                case_stats[cid]['case_name'] = item['case_name']
            if 'content' in item:
                content = item['content']
                if isinstance(content, list):
                    content = '; '.join(content)
                case_stats[cid]['contents'].add(content)

        # ---------------- 3. 最终排序 (引入规模惩罚) ----------------
        # 某些 Case (如 1883) 天然容易命中，需要除以一个系数
        # 这里的系数可以通过统计 sources 的多样性来处理
        
        final_list = []
        for cid, stats in case_stats.items():
            # 简单的惩罚逻辑：如果这个 Case 是超级热点（比如名字里包含“通用”、“未执行”等），可以手动降权
            # 或者简单地：Score
            
            final_score = stats['total_score']
            
            # 【新增】多样性奖励：多路召回命中的Case给予额外奖励
            # 如果命中了3路以上，给予额外加权
            source_count = len(stats['sources'])
            if source_count >= 3:
                diversity_bonus = 1.2  # 3路以上奖励20%
            elif source_count >= 2:
                diversity_bonus = 1.1  # 2路奖励10%
            else:
                diversity_bonus = 1.0
            
            final_score *= diversity_bonus
            
            # # 如果仅仅靠 RawText 命中，而且分数不高，降权,思考过后觉得可以先去掉这个逻辑,因为肯定其他的比这个得分高,加不加影响不大
            # if len(stats['sources']) == 1 and 'RawText' in stats['sources']:
            #     final_score *= configs["retrieval"].raw_text_threshold

            final_list.append({
                "case_id": cid,
                "case_name": stats['case_name'],
                "vote_count": stats['vote_count'],
                "conf_score": round(final_score, 4),
                "sources": list(stats['sources']),
                "matched_contents": list(stats['contents'])[:configs["retrieval"].reasoning_top_k],
                "source_count": source_count  # 新增字段，用于调试
            })

        # 排序：优先看总分 (Graph 路已经加权了，所以 Graph 命中的会排前面)
        sorted_cases = sorted(
            final_list, 
            key=lambda x: (x['conf_score'], x['source_count']), # 先按总分，再按多样性
            reverse=True
        )
            
        return sorted_cases[:top_k]

    def update_all_embeddings(self, batch_size=100, scene=None):
        """
        更新所有 Fact 节点的 embedding 向量（用于模型切换后重新生成向量）
        
        Args:
            batch_size: 每批处理的节点数量
            scene: 可选，按场景过滤更新
        
        Returns:
            dict: 更新统计信息
                - total: 总处理数
                - success: 成功数
                - failed: 失败数
                - failed_ids: 失败的 fact elementId 列表
        """
        logger.info(f"开始更新 embedding (场景过滤: {scene or '全部'})...")
        
        stats = {"total": 0, "success": 0, "failed": 0, "failed_ids": []}
        
        try:
            with self.driver.session() as session:
                skip_count = 0
                
                if scene:
                    dim_result = session.run("""
                        MATCH (f:Fact)
                        WHERE f.scene = $scene AND f.text IS NOT NULL
                        WITH f
                        LIMIT 1
                        RETURN f.elementId as fact_id, f.text as text
                    """, scene=scene)
                else:
                    dim_result = session.run("""
                        MATCH (f:Fact)
                        WHERE f.text IS NOT NULL
                        WITH f
                        LIMIT 1
                        RETURN f.elementId as fact_id, f.text as text
                    """)
                
                dim_fact = dim_result.single()
                if dim_fact:
                    sample_vector = self.get_ollama_embedding(dim_fact['text'])
                    actual_dim = len(sample_vector[0]) if isinstance(sample_vector[0], list) else len(sample_vector)
                    if actual_dim != self.vector_dim:
                        self.vector_dim = actual_dim
                        logger.warning(f"检测到 embedding 维度变化，更新为 {self.vector_dim}")
                
                while True:
                    if scene:
                        result = session.run("""
                            MATCH (f:Fact)
                            WHERE f.scene = $scene AND f.text IS NOT NULL
                            RETURN f.elementId as fact_id, f.text as text
                            SKIP $skip_count
                            LIMIT $batch_size
                        """, scene=scene, skip_count=skip_count, batch_size=batch_size)
                    else:
                        result = session.run("""
                            MATCH (f:Fact)
                            WHERE f.text IS NOT NULL
                            RETURN f.elementId as fact_id, f.text as text
                            SKIP $skip_count
                            LIMIT $batch_size
                        """, skip_count=skip_count, batch_size=batch_size)
                    
                    facts = list(result)
                    if not facts:
                        break
                    
                    stats["total"] += len(facts)
                    
                    for fact in facts:
                        try:
                            if not fact['text']:
                                continue
                            
                            new_vector = self.get_ollama_embedding(fact['text'])
                            
                            session.run("""
                                MATCH (f:Fact)
                                WHERE f.elementId = $fact_id
                                SET f.embedding = $vector,
                                    f.updated_at = datetime()
                            """, fact_id=fact['fact_id'], vector=new_vector)
                            
                            stats["success"] += 1
                            
                        except Exception as e:
                            stats["failed"] += 1
                            stats["failed_ids"].append(fact['fact_id'])
                            logger.error(f"更新 embedding 失败: {fact['fact_id']}, 错误: {str(e)}")
                    
                    skip_count += len(facts)
                    logger.info(f"已处理 {stats['total']} 条记录...")
                
                logger.info(f"Embedding 更新完成: 成功 {stats['success']}, 失败 {stats['failed']}")
                
                if stats["failed_ids"]:
                    logger.warning(f"失败的 fact elementId: {stats['failed_ids']}")
                
                self.rebuild_vector_index()
        except Exception as e:
            logger.error(f"更新 embedding 过程出错", exc_info=True)
        
        return stats

    def update_embedding_by_id(self, fact_id):
        """
        通过 elementId 更新单个 Fact 节点的 embedding
        
        Args:
            fact_id: Fact 节点的 elementId
        
        Returns:
            bool: 是否成功
        """
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (f:Fact)
                    WHERE f.elementId = $fact_id
                    RETURN f.elementId as fact_id, f.text as text
                """, fact_id=fact_id)
                
                fact = result.single()
                if not fact:
                    logger.error(f"未找到 fact: {fact_id}")
                    return False
                
                if not fact['text']:
                    logger.error(f"Fact {fact_id} 没有 text 内容")
                    return False
                
                new_vector = self.get_ollama_embedding(fact['text'])
                
                session.run("""
                    MATCH (f:Fact)
                    WHERE f.elementId = $fact_id
                    SET f.embedding = $vector,
                        f.updated_at = datetime()
                """, fact_id=fact_id, vector=new_vector)
                
                logger.info(f"成功更新 fact embedding: {fact_id}")
                return True
                
        except Exception as e:
            logger.error(f"更新 fact embedding 失败: {fact_id}, 错误: {str(e)}")
            return False

    def rebuild_vector_index(self):
        """
        重建向量索引（用于确保新生成的 embedding 能被索引）
        
        Returns:
            bool: 是否成功
        """
        logger.info("正在重建向量索引...")
        
        try:
            with self.driver.session() as session:
                session.run("DROP INDEX fact_embedding_idx IF EXISTS")
                
                session.run(f"""
                    CREATE VECTOR INDEX fact_embedding_idx
                    FOR (f:Fact) ON (f.embedding)
                    OPTIONS {{indexConfig: {{
                        `vector.dimensions`: {self.vector_dim},
                        `vector.similarity_function`: 'cosine'
                    }}}}
                """)
            
            logger.info("向量索引重建完成")
            return True
            
        except Exception as e:
            logger.error(f"重建向量索引失败: {e}", exc_info=True)
            return False

    async def update_all_embeddings_async(self, batch_size=100, scene=None, concurrency=10):
        """
        异步批量更新所有 Fact 节点的 embedding 向量（用于模型切换后重新生成向量）
        使用 semaphore 控制并发数量
        
        Args:
            batch_size: 每批从数据库获取的节点数量
            scene: 可选，按场景过滤更新
            concurrency: 最大并发请求数
        
        Returns:
            dict: 更新统计信息
                - total: 总处理数
                - success: 成功数
                - failed: 失败数
                - failed_ids: 失败的 fact elementId 列表
        """
        logger.info(f"开始异步更新 embedding (场景过滤: {scene or '全部'}, 并发数: {concurrency})...")
        
        stats = {"total": 0, "success": 0, "failed": 0, "failed_ids": []}
        
        semaphore = asyncio.Semaphore(concurrency)
        
        try:
            with self.driver.session() as session:
                skip_count = 0
                
                if scene:
                    dim_result = session.run("""
                        MATCH (f:Fact)
                        WHERE f.scene = $scene AND f.text IS NOT NULL
                        WITH f
                        LIMIT 1
                        RETURN f.elementId as fact_id, f.text as text
                    """, scene=scene)
                else:
                    dim_result = session.run("""
                        MATCH (f:Fact)
                        WHERE f.text IS NOT NULL
                        WITH f
                        LIMIT 1
                        RETURN f.elementId as fact_id, f.text as text
                    """)
                
                dim_fact = dim_result.single()
                if dim_fact:
                    # 使用第一个get_ollama_embedding_async函数
                    sample_vector = await self.get_ollama_embedding_async(dim_fact['text'])
                    actual_dim = len(sample_vector)
                    if actual_dim != self.vector_dim:
                        self.vector_dim = actual_dim
                        logger.warning(f"检测到 embedding 维度变化，更新为 {self.vector_dim}")
                
                async def process_batch(batch_facts):
                    async with semaphore:
                        async with aiohttp.ClientSession() as http_session:
                            tasks = []
                            for fact in batch_facts:
                                if not fact['text']:
                                    continue
                                task = self._update_single_embedding_async(fact, http_session, semaphore, stats)
                                tasks.append(task)
                            await asyncio.gather(*tasks)
                
                while True:
                    if scene:
                        result = session.run("""
                            MATCH (f:Fact)
                            WHERE f.scene = $scene AND f.text IS NOT NULL
                            RETURN f.elementId as fact_id, f.text as text
                            SKIP $skip_count
                            LIMIT $batch_size
                        """, scene=scene, skip_count=skip_count, batch_size=batch_size)
                    else:
                        result = session.run("""
                            MATCH (f:Fact)
                            WHERE f.text IS NOT NULL
                            RETURN f.elementId as fact_id, f.text as text
                            SKIP $skip_count
                            LIMIT $batch_size
                        """, skip_count=skip_count, batch_size=batch_size)
                    
                    facts = list(result)
                    if not facts:
                        break
                    
                    stats["total"] += len(facts)
                    await process_batch(facts)
                    skip_count += len(facts)
                    logger.info(f"已处理 {stats['total']} 条记录...")
                
                logger.info(f"Embedding 更新完成: 成功 {stats['success']}, 失败 {stats['failed']}")
                
                if stats["failed_ids"]:
                    logger.warning(f"失败的 fact elementId 数量: {len(stats['failed_ids'])}")
                
                await self.rebuild_vector_index_async()
        except Exception as e:
            logger.error(f"异步更新 embedding 过程出错", exc_info=True)
        
        return stats

    async def _update_single_embedding_async(self, fact, session, semaphore, stats):
        """
        异步更新单个 Fact 节点的 embedding
        """
        try:
            new_vector = await self.get_ollama_embedding_async(fact['text'], session=session, semaphore=semaphore)
            
            with self.driver.session() as neo4j_session:
                neo4j_session.run("""
                    MATCH (f:Fact)
                    WHERE f.elementId = $fact_id
                    SET f.embedding = $vector,
                        f.updated_at = datetime()
                """, fact_id=fact['fact_id'], vector=new_vector)
            
            stats["success"] += 1
            
        except Exception as e:
            stats["failed"] += 1
            stats["failed_ids"].append(fact['fact_id'])
            logger.error(f"更新 embedding 失败: {fact['fact_id']}, 错误: {str(e)}")

    async def update_embedding_by_id_async(self, fact_id, concurrency=10):
        """
        通过 elementId 异步更新单个 Fact 节点的 embedding
        
        Args:
            fact_id: Fact 节点的 elementId
            concurrency: 并发控制信号量（默认10）
        
        Returns:
            bool: 是否成功
        """
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (f:Fact)
                    WHERE f.elementId = $fact_id
                    RETURN f.elementId as fact_id, f.text as text
                """, fact_id=fact_id)
                
                fact = result.single()
                if not fact:
                    logger.error(f"未找到 fact: {fact_id}")
                    return False
                
                if not fact['text']:
                    logger.error(f"Fact {fact_id} 没有 text 内容")
                    return False
                
                semaphore = asyncio.Semaphore(concurrency)
                new_vector = await self.get_ollama_embedding_async(fact['text'], semaphore=semaphore)
                
                session.run("""
                    MATCH (f:Fact)
                    WHERE f.elementId = $fact_id
                    SET f.embedding = $vector,
                        f.updated_at = datetime()
                """, fact_id=fact_id, vector=new_vector)
                
                logger.info(f"成功更新 fact embedding: {fact_id}")
                return True
                
        except Exception as e:
            logger.error(f"更新 fact embedding 失败: {fact_id}, 错误: {str(e)}")
            return False

    async def rebuild_vector_index_async(self):
        """
        异步重建向量索引（用于确保新生成的 embedding 能被索引）
        
        Returns:
            bool: 是否成功
        """
        logger.info("正在重建向量索引...")
        
        try:
            with self.driver.session() as session:
                session.run("DROP INDEX fact_embedding_idx IF EXISTS")
                
                session.run(f"""
                    CREATE VECTOR INDEX fact_embedding_idx IF NOT EXISTS
                    FOR (f:Fact) ON (f.embedding)
                    OPTIONS {{indexConfig: {{
                        `vector.dimensions`: {self.vector_dim},
                        `vector.similarity_function`: 'cosine'
                    }}}}
                """)
            
            logger.info("向量索引重建完成")
            return True
            
        except Exception as e:
            logger.error(f"重建向量索引失败: {e}", exc_info=True)
            return False
    
    @contextmanager
    def session_scope(self):
        session = self.driver.session()
        try:
            yield session
        finally:
            session.close()


if __name__ == "__main__":
    # 1. 准备数据
    with open("test/triple_add_worker_chunk.json", "r", encoding="utf8") as f:
        raw_data = json.load(f)

    # 2. 初始化系统
    # rag = RailwayGraphRAG(NEO4J_URI, NEO4J_AUTH, init_schema=True)
    rag = RailwayGraphRAG(NEO4J_URI, NEO4J_AUTH)
    # rag.delete_data_by_scene(scene="成都局")
    # rag.delete_all_graph()
    # rag.close()
    try:
        # 3. 数据入库 (增量)
        rag.ingest_data(raw_data[:4], scene="成都局")
        # print(1)

        logger.info(f"开始跑批量测试case")
        import pandas as pd
        import ast
        datas = pd.read_excel("../使用规则/测试结果/results_cleaned1203.xlsx")
        test_result = []
        for line in datas.loc[:, :].values:
            # logger.info(line)
            query = line[4]
            try:
                triples = ast.literal_eval(line[7])
            except:
                logger.info(line[7])
                test_result.append([1, 2])
                continue
            results = rag.hybrid_search_with_voting(query, triples, top_k=5, scene="成都局", worker_id=123)
            
            if len(results) < 2:
                logger.info(f"最终结果是：{results}")
                test_result.append([results[0]["case_id"], results, 0])
            else:
                test_result.append([results[0]["case_id"], results, results[1]["case_id"]])

        # logger.info(test_result)
        test_results = [test_result[i] if i < len(test_result) else [0, 1, 0] for i in range(len(datas))]
        datas["图谱召回case_id"] = [t[0] for t in test_results]
        datas["图谱召回top_2"] = [t[1] for t in test_results]
        datas["图谱召回2_case_id"] = [t[2] for t in test_results]

        datas.to_excel("tup_results_cleaned0107.xlsx", index=False)

    finally:
        rag.close()