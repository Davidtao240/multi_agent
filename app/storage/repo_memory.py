"""记忆存储仓库 —— V1 占位实现。

V1 暂不引入 Chroma 向量检索，仅提供接口预留。
后续版本可接入 Case Memory、Error Memory 等。
"""

from __future__ import annotations

from app.core.logger import logger


async def search_memory(query: str, top_k: int = 3) -> list[dict]:
    """搜索历史记忆（V1 占位）。

    后续可接入 Chroma 向量检索。

    Returns:
        命中的记忆列表，每项包含 content / score / source。
    """
    logger.info(f"Memory search 被调用（V1 占位）: query={query}")
    return []


async def save_memory(content: str, metadata: dict | None = None) -> None:
    """保存记忆条目（V1 占位）。"""
    logger.info(f"Memory save 被调用（V1 占位）: content={content[:50]}")
