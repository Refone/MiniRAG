"""环境与路径配置：从 `.env` 读取外部服务配置，并提供项目路径常量。

`.env` 的定位不依赖第三方模块：`PROJECT_ROOT/.env` 优先，否则从本文件位置
向上找第一个 `.env`；找不到就跳过（容器里通常用环境变量注入）。
路径默认由项目结构推导；`OUTPUT_DIR_LOG_DIR` 例外，可由 `.env` 覆盖文件日志目录。
"""

import os
from enum import StrEnum
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = [
    "PROJECT_ROOT",
    "FIXTURES_DIR",
    "IMPORT_TMP_DIR",
    "UPLOAD_TMP_DIR",
    "LOG_DIR",
    "TMP_DIR",
    "fixture_path",
    "runtime_tmp_dir",
    "snapshot_path",
    "ENV_CONFIG",
]


# --------------------------------------------------------------------------- #
# 项目根定位
# --------------------------------------------------------------------------- #
# 项目根目录的“地标”：命中任意一项即认为该目录是项目根
_PROJECT_MARKERS = ("pyproject.toml", "uv.lock", ".env")


def get_project_root() -> Path:
    """定位项目根目录。

    1. 环境变量 `PROJECT_ROOT` 优先（生产 / 容器 / CI 显式指定）；
    2. 否则从本文件位置向上找含项目标记的目录；
    3. 都没有则抛 `FileNotFoundError`。
    """
    env_root = os.getenv("PROJECT_ROOT")
    if env_root:
        candidate = Path(env_root).resolve()
        if candidate.is_dir():
            return candidate

    directory = Path(__file__).parent.resolve()
    while True:
        if any((directory / marker).exists() for marker in _PROJECT_MARKERS):
            return directory
        parent = directory.parent
        if parent == directory:
            break
        directory = parent

    raise FileNotFoundError(
        f"未找到项目根目录（需包含 {_PROJECT_MARKERS} 之一），"
        "且未设置环境变量 PROJECT_ROOT"
    )


# --------------------------------------------------------------------------- #
# 路径常量（导入时静态计算）
# --------------------------------------------------------------------------- #
PROJECT_ROOT = get_project_root()


def _resolve_var_dir(env_name: str, default: Path) -> Path:
    """运行时目录支持 .env 覆盖; 相对路径按项目根解析 (容器内即 /app)。"""
    raw = (os.getenv(env_name) or "").strip()
    if not raw:
        return default
    path = Path(raw).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


# 调试 / 测试样例输入（各节点 __main__ 与 pytest 共用）
FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures"

# var/ 下的运行时目录
VAR_DIR = PROJECT_ROOT / "var"
IMPORT_TMP_DIR = VAR_DIR / "import"
UPLOAD_TMP_DIR = VAR_DIR / "uploads"
LOG_DIR = _resolve_var_dir("OUTPUT_DIR_LOG_DIR", VAR_DIR / "logs")
TMP_DIR = VAR_DIR / "tmp"


# --------------------------------------------------------------------------- #
# 路径函数
# --------------------------------------------------------------------------- #
def fixture_path(name: str) -> Path:
    """`tests/fixtures/` 下的样例文件，避免各处硬编码目录名。"""
    return FIXTURES_DIR / name


def runtime_tmp_dir() -> Path:
    """运行时临时目录（`var/tmp`），节点 `__main__` 调试产物落点。"""
    return TMP_DIR


def snapshot_path(name: str) -> str:
    """节点 `__main__` 调试快照的默认落点：`var/tmp/<name>`。"""
    return str(runtime_tmp_dir() / name)


# --------------------------------------------------------------------------- #
# .env 定位
# --------------------------------------------------------------------------- #
def _find_env_file() -> Path | None:
    """定位 .env：`PROJECT_ROOT/.env` 优先，否则向上找第一个 .env。"""
    candidate = PROJECT_ROOT / ".env"
    if candidate.is_file():
        return candidate

    current = Path(__file__).resolve().parent
    while True:
        candidate = current / ".env"
        if candidate.is_file():
            return candidate
        parent = current.parent
        if parent == current:  # 到达根目录, 父目录等于自己
            return None
        current = parent


BASE_CONFIG = {
    "env_file": _find_env_file(),
    "env_file_encoding": "utf-8",
    "extra": "ignore",
}


# --------------------------------------------------------------------------- #
# 配置模型
# --------------------------------------------------------------------------- #
class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class LogSettings(BaseSettings):
    model_config = SettingsConfigDict(**BASE_CONFIG, env_prefix="LOG_")

    console_enable: bool = False
    console_level: LogLevel = LogLevel.INFO
    file_enable: bool = False
    file_level: LogLevel = LogLevel.DEBUG
    file_retention: str = "7 days"


class MineruSettings(BaseSettings):
    model_config = SettingsConfigDict(**BASE_CONFIG, env_prefix="MINERU_")

    base_url: str = "https://mineru.net/api/v4"
    api_key: str = ""


class MinioSettings(BaseSettings):
    model_config = SettingsConfigDict(**BASE_CONFIG, env_prefix="MINIO_")

    endpoint: str = "127.0.0.1:9000"
    access_key: str = "minioadmin"
    secret_key: str = "minioadmin"
    bucket_name: str = "minirag"
    image_dir: str = "markdown-images"
    origin_dir: str = "origin-files"
    markdown_dir: str = "final-markdowns"
    chunks_dir: str = "chunks-json"
    secure: bool = False


class MilvusSettings(BaseSettings):
    model_config = SettingsConfigDict(**BASE_CONFIG, env_prefix="MILVUS_")

    endpoint: str = "127.0.0.1:19530"
    collection_docs: str = "minirag_docs"
    collection_chunks: str = "minirag_chunks"


class MongoDBSettings(BaseSettings):
    model_config = SettingsConfigDict(**BASE_CONFIG, env_prefix="MONGODB_")

    uri: str = "mongodb://localhost:27017"
    db_name: str = "minirag"


class DashscopeSettings(BaseSettings):
    model_config = SettingsConfigDict(**BASE_CONFIG, env_prefix="DASHSCOPE_")

    api_key: str = ""
    base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    # LLM
    llm_model: str = "deepseek-v4.1-flash"
    llm_rpm: int = 500

    # VLM
    vlm_model: str = "qwen3-vl-plus"
    vlm_rpm: int = 3000

    # Embedding
    embedding_model: str = "text-embedding-v4"
    embedding_rpm: int = 1000
    embedding_dense_dimension: int = 1024
    embedding_batch_size: int = 10

    # Reranker
    rerank_model: str = "qwen3.7-text-rerank"
    rerank_rpm: int = 3000
    rerank_max_text_length: int = 30000

    # Web Search MCP
    web_search_mcp_url: str = "https://dashscope.aliyuncs.com/api/v1/mcps/WebSearch/mcp"
    web_search_mcp_tool_name: str = "bailian_web_search"


class EnvConfig(BaseSettings):
    log: LogSettings = Field(default_factory=LogSettings)
    mineru: MineruSettings = Field(default_factory=MineruSettings)
    minio: MinioSettings = Field(default_factory=MinioSettings)
    milvus: MilvusSettings = Field(default_factory=MilvusSettings)
    mongodb: MongoDBSettings = Field(default_factory=MongoDBSettings)
    dashscope: DashscopeSettings = Field(default_factory=DashscopeSettings)


ENV_CONFIG = EnvConfig()

if __name__ == "__main__":
    from rich import print as rprint

    rprint(ENV_CONFIG)
