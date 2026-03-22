"""LLM 模型接入层 —— 统一管理 ChatOpenAI 实例。

适配 langchain-openai >= 1.1。
"""

from __future__ import annotations

from functools import lru_cache

from langchain_openai import ChatOpenAI

from app.core.config import get_settings


@lru_cache()
def get_llm(temperature: float = 0.3) -> ChatOpenAI:
    """获取默认 LLM 实例。"""
    settings = get_settings()
    return ChatOpenAI(
        model=settings.openai_model_name,
        api_key=settings.openai_api_key,
        base_url=settings.openai_api_base,
        temperature=temperature,
        max_retries=2,
    )


def get_creative_llm() -> ChatOpenAI:
    """获取用于创意/方案生成的高 temperature LLM。"""
    settings = get_settings()
    return ChatOpenAI(
        model=settings.openai_model_name,
        api_key=settings.openai_api_key,
        base_url=settings.openai_api_base,
        temperature=0.7,
        max_retries=2,
    )


def get_structured_llm(schema, *, temperature: float = 0.3, method: str = "json_schema"):
    """获取带有结构化输出的 LLM 实例。

    使用 with_structured_output 将 LLM 绑定到 Pydantic Schema，
    返回值将直接是 Pydantic 模型实例。
    """
    llm = get_llm(temperature)
    return llm.with_structured_output(schema, method=method)
