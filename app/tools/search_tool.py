"""Search Tool —— 可选的轻量外部资料搜索。

V1 仅提供简单的占位实现，后续可升级为 RAG 检索与内部知识库。
"""

from __future__ import annotations

from app.core.logger import logger


def search_references(query: str, max_results: int = 5) -> list[dict]:
    """搜索参考资料（V1 占位实现）。

    V1 版本返回空结果，后续可接入：
    - Chroma 向量检索
    - 外部搜索 API
    - 内部知识库

    Args:
        query: 搜索关键词
        max_results: 最大返回条数

    Returns:
        搜索结果列表，每项包含 title / content / source。
    """
    logger.info(f"Search Tool 被调用（V1 占位）: query={query}")

    # V1 占位：返回空列表
    # 后续可替换为 Chroma 或外部搜索实现
    return []
