"""全局配置模块，基于 pydantic-settings 管理环境变量。"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# 加载 .env 文件
from dotenv import load_dotenv

load_dotenv(BASE_DIR / ".env")


class Settings(BaseModel):
    """应用配置。"""

    # LLM
    openai_api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_api_base: str = Field(
        default_factory=lambda: os.getenv("OPENAI_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    )
    openai_model_name: str = Field(
        default_factory=lambda: os.getenv("OPENAI_MODEL_NAME", "qwen-max")
    )
    openai_timeout_seconds: float = Field(
        default_factory=lambda: float(os.getenv("OPENAI_TIMEOUT_SECONDS", "180"))
    )
    structured_output_method: str = Field(
        default_factory=lambda: os.getenv("STRUCTURED_OUTPUT_METHOD", "function_calling")
    )

    # LangSmith
    langchain_tracing_v2: bool = Field(
        default_factory=lambda: os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
    )
    langchain_api_key: str = Field(default_factory=lambda: os.getenv("LANGCHAIN_API_KEY", ""))
    langchain_project: str = Field(
        default_factory=lambda: os.getenv("LANGCHAIN_PROJECT", "multi-agent-v1")
    )

    # Database
    database_url: str = Field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite+aiosqlite:///{BASE_DIR / 'data' / 'tasks.db'}"
        )
    )

    # App
    app_env: str = Field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    max_reflow_count: int = Field(
        default_factory=lambda: int(os.getenv("MAX_REFLOW_COUNT", "2"))
    )
    prompt_version: str = Field(
        default_factory=lambda: os.getenv("PROMPT_VERSION", "v1")
    )

    # Memory / RAG
    memory_enabled: bool = Field(
        default_factory=lambda: os.getenv("MEMORY_ENABLED", "false").lower() == "true"
    )
    memory_top_k: int = Field(
        default_factory=lambda: int(os.getenv("MEMORY_TOP_K", "3"))
    )
    memory_context_max_chars: int = Field(
        default_factory=lambda: int(os.getenv("MEMORY_CONTEXT_MAX_CHARS", "1800"))
    )
    memory_item_max_chars: int = Field(
        default_factory=lambda: int(os.getenv("MEMORY_ITEM_MAX_CHARS", "900"))
    )
    memory_embedding_dimensions: int = Field(
        default_factory=lambda: int(os.getenv("MEMORY_EMBEDDING_DIMENSIONS", "384"))
    )

    # Paths
    data_dir: Path = Field(default=BASE_DIR / "data")
    templates_dir: Path = Field(default=BASE_DIR / "app" / "tools" / "templates")
    output_dir: Path = Field(default=BASE_DIR / "output")
    memory_persist_dir: Path = Field(
        default_factory=lambda: Path(os.getenv("MEMORY_PERSIST_DIR", BASE_DIR / "data" / "chroma"))
    )
    checkpoint_dir: Path = Field(
        default_factory=lambda: Path(os.getenv("CHECKPOINT_DIR", BASE_DIR / "data" / "checkpoints"))
    )


@lru_cache()
def get_settings() -> Settings:
    """获取全局配置单例。"""
    return Settings()
