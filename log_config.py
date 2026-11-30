import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler
from config.config_loader import configs


BASE_LOG_DIR = configs["log"].log_dir
MAX_BYTES = configs["log"].max_size_mb
BACKUP_COUNT = configs["log"].backup_count
LEVEL = configs["log"].level


def _get_log_dir():
    """按天创建日志目录：logs/YYYY-MM-DD"""
    today = datetime.now().strftime("%Y-%m-%d")
    log_dir = os.path.join(BASE_LOG_DIR, today)
    os.makedirs(log_dir, exist_ok=True)
    return log_dir


def _get_log_file_path():
    """日志文件名：YYYYMMDD_HHMMSS.log"""
    filename = datetime.now().strftime("%Y%m%d_%H%M%S.log")
    return os.path.join(_get_log_dir(), filename)


def setup_logger(
    name="app",
    level=LEVEL,
):
    if level == "ERROR":
        level = logging.ERROR
    elif level == "DEBUG":
        level = logging.DEBUG
    else:
        level = logging.INFO
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # ⚠️ 防止重复初始化（非常关键）
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(filename)s:%(lineno)d | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # ===== 控制台 Handler =====
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # ===== 文件 Handler（10MB 自动切分）=====
    file_handler = RotatingFileHandler(
        filename=_get_log_file_path(),
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger

logger = setup_logger(level=LEVEL)
