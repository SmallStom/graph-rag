from pydantic import Field
from pydantic_settings import BaseSettings
from typing import Optional


class AppConfig(BaseSettings):
    name: str = Field(default="knowledge-agent", alias="APP_NAME")
    debug: bool = Field(default=False, alias="APP_DEBUG")
    host: str = Field(default="0.0.0.0", alias="APP_HOST")
    port: int = Field(default=8007, alias="APP_PORT")


class LogConfig(BaseSettings):
    level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_dir: str = Field(default="logs", alias="LOG_DIR")
    max_size_mb: int = Field(default=10, alias="LOG_MAX_SIZE_MB")
    backup_count: int = Field(default=100, alias="LOG_BACKUP_COUNT")


class ModelConfig(BaseSettings):
    embedding_dim: int = Field(default=1536, alias="EMBEDDING_DIM")
    model_host: str = Field(default="http://localhost:11434/api/embeddings", alias="MODEL_HOST")
    model_name: str = Field(default="", alias="MODEL_NAME")
    model_api_key: str = Field(default="", alias="MODEL_API_KEY")
    model_type: str = Field(default="ollama", alias="MODEL_TYPE")  # ollama 或 openai


class RetrievalConfig(BaseSettings):
    default_scene: str = Field(default="default", alias="DEFAULT_SCENE")
    top_k: int = Field(default=5, alias="TOP_K")
    entity_fact_threshold: float = Field(default=3.0, alias="ENTITY_FACT_THRESHOLD")
    entity_threshold: float = Field(default=1.8, alias="ENTITY_THRESHOLD")
    graph_threshold: float = Field(default=1.5, alias="GRAPH_THRESHOLD")
    raw_text_threshold: float = Field(default=0.5, alias="RAW_TEXT_THRESHOLD")
    reasoning_top_k: int = Field(default=10, alias="REASONING_TOP_K")
    init_schema: bool = Field(default=False, alias="INIT_SCHEMA")
    # 新增配置项
    fact_vector_threshold: float = Field(default=0.75, alias="FACT_VECTOR_THRESHOLD")
    case_vector_threshold: float = Field(default=0.65, alias="CASE_VECTOR_THRESHOLD")
    min_entity_length: int = Field(default=2, alias="MIN_ENTITY_LENGTH")
    # 高频实体过滤配置
    high_frequency_entities: str = Field(default="司机,列车,铁路", alias="HIGH_FREQUENCY_ENTITIES")
    # 召回倍数配置
    retrieval_multiplier: int = Field(default=4, alias="RETRIEVAL_MULTIPLIER")
    # 规模惩罚系数
    size_penalty_factor: float = Field(default=0.5, alias="SIZE_PENALTY_FACTOR")
    # IDF降权系数
    idf_penalty_factor: float = Field(default=0.5, alias="IDF_PENALTY_FACTOR")


class GraphConfig(BaseSettings):
    uri: str = Field(default="bolt://localhost:7687", alias="NEO4J_URI")
    user: str = Field(default="neo4j", alias="NEO4J_USER")
    password: str = Field(default="", alias="NEO4J_PASSWORD")


class ServerConfig(BaseSettings):
    host: str = Field(default="0.0.0.0", alias="APP_HOST")
    port: int = Field(default=8007, alias="APP_PORT")