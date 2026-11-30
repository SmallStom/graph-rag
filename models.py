from pydantic import BaseModel, field_validator, model_validator, ConfigDict
from typing import List, Optional
from pydantic_core import PydanticUndefinedType



# --- 请求模型 ---
class Triple(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    head: str
    head_type: str
    relation: str
    tail: str
    tail_type: str
    chunk_ids: List[int] = []

    @field_validator('head', 'head_type', 'relation', 'tail', 'tail_type')
    @classmethod
    def validate_not_empty(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('字段不能为空')
        return v.strip()

    @field_validator('chunk_ids')
    @classmethod
    def validate_chunk_ids(cls, v):
        if not isinstance(v, list):
            raise ValueError('chunk_ids 必须是列表')
        return v


class IngestCase(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    case_id: str
    name: str
    scene: str
    worker_ids: List[int]
    triples: List[Triple]

    @field_validator('case_id', 'name', 'scene')
    @classmethod
    def validate_not_empty(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('字段不能为空')
        return v.strip()

    @field_validator('worker_ids')
    @classmethod
    def validate_worker_ids(cls, v):
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError('worker_ids 不能为空')
        if not all(isinstance(wid, int) and wid > 0 for wid in v):
            raise ValueError('worker_ids 必须是正整数列表')
        return v

    @field_validator('triples')
    @classmethod
    def validate_triples(cls, v):
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError('triples 不能为空')
        return v


# 1. 更新工种 ID 的请求体
class UpdateWorkerRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    old_id: int
    new_id: int
    scene: str = "chengduju"

    @field_validator('old_id', 'new_id')
    @classmethod
    def validate_worker_id(cls, v):
        if not isinstance(v, int) or v <= 0:
            raise ValueError('工种ID必须是正整数')
        return v

    @field_validator('scene')
    @classmethod
    def validate_scene(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('场景名称不能为空')
        return v.strip()

    @model_validator(mode='after')
    def validate_ids_not_equal(self):
        if self.old_id == self.new_id:
            raise ValueError('old_id 和 new_id 不能相同')
        return self


class DeleteWorkerRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    worker_id: int
    scene: str = "chengduju"

    @field_validator('worker_id')
    @classmethod
    def validate_worker_id(cls, v):
        if not isinstance(v, int) or v <= 0:
            raise ValueError('工种ID必须是正整数')
        return v

    @field_validator('scene')
    @classmethod
    def validate_scene(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('场景名称不能为空')
        return v.strip()

# 2. 搜索请求中的三元组模型
class SearchTriple(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    head: Optional[str] = ""
    head_type: Optional[str] = ""
    relation: Optional[str] = ""
    tail: Optional[str] = ""
    tail_type: Optional[str] = ""

    @field_validator('head', 'head_type', 'relation', 'tail', 'tail_type')
    @classmethod
    def validate_optional_fields(cls, v):
        if v is not None and isinstance(v, str):
            return v.strip()
        return v


# 3. 搜索接口的请求体
class SearchRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    query_text: str
    extracted_triples: List[SearchTriple] = []
    top_k: int = 5
    scene: str = "chengduju"
    worker_id: Optional[int] = None

    @field_validator('query_text')
    @classmethod
    def validate_query_text(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('查询文本不能为空')
        return v.strip()

    @field_validator('top_k')
    @classmethod
    def validate_top_k(cls, v):
        if not isinstance(v, int) or v <= 0 or v > 100:
            raise ValueError('top_k 必须是1到100之间的整数')
        return v

    @field_validator('scene')
    @classmethod
    def validate_scene(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('场景名称不能为空')
        return v.strip()

    @field_validator('worker_id')
    @classmethod
    def validate_worker_id(cls, v):
        if v is not None and (not isinstance(v, int) or v <= 0):
            raise ValueError('工种ID必须是正整数')
        return v

    @model_validator(mode='after')
    def validate_at_least_one_search_condition(self):
        if not self.query_text.strip() and not self.extracted_triples:
            raise ValueError('query_text 和 extracted_triples 至少需要提供一个')
        return self


class UpdateCaseRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    scene: str
    case_id: str
    case_name: str
    worker_ids: List[int]

    @field_validator('scene', 'case_id', 'case_name')
    @classmethod
    def validate_not_empty(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('字段不能为空')
        return v.strip()

    @field_validator('worker_ids')
    @classmethod
    def validate_worker_ids(cls, v):
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError('worker_ids 不能为空')
        if not all(isinstance(wid, int) and wid > 0 for wid in v):
            raise ValueError('worker_ids 必须是正整数列表')
        return v


class DeleteCaseRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    
    scene: str
    case_id: str

    @field_validator('scene', 'case_id')
    @classmethod
    def validate_not_empty(cls, v):
        if not v or not isinstance(v, str) or v.strip() == '':
            raise ValueError('字段不能为空')
        return v.strip()
