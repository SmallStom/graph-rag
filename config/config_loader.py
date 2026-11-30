import os
from dotenv import load_dotenv
from config.schema import AppConfig, LogConfig, ModelConfig, RetrievalConfig, GraphConfig, ServerConfig


load_dotenv()


def load_config():
    return {
        "app": AppConfig(),
        "log": LogConfig(),
        "model": ModelConfig(),
        "retrieval": RetrievalConfig(),
        "graph": GraphConfig(),
        "server": ServerConfig(),
    }


configs = load_config()
