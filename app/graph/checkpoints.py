"""LangGraph Checkpoint 存储配置。

V1 使用内存存储，后续可替换为 SQLite / PostgreSQL 持久化。
"""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver


def get_checkpointer() -> MemorySaver:
    """获取 checkpoint 存储实例。"""
    return MemorySaver()
