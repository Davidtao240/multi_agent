"""Planner Agent —— 需求澄清、任务拆解、识别缺失信息。

适配 langchain >= 1.2 / langchain-openai >= 1.1 的 with_structured_output API。
节点函数接收 AgentState (TypedDict) 并返回 dict 更新。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_structured_llm
from app.core.logger import logger
from app.core.prompts import PLANNER_SYSTEM_PROMPT, PLANNER_USER_PROMPT
from app.graph.state import AgentState
from app.schemas.requirement import ClarifiedRequirement


def planner_node(state: AgentState) -> dict:
    """Planner 节点：分析用户需求并输出结构化的需求澄清结果。"""
    logger.info("Planner Agent 开始执行", extra={"node": "planner"})

    user_input = state.get("normalized_input") or state.get("user_input", "")
    human_feedback = state.get("human_feedback", "")

    extra_context = ""
    if human_feedback:
        extra_context = f"用户补充说明：\n{human_feedback}"

    # 使用 with_structured_output 绑定 Pydantic Schema
    structured_llm = get_structured_llm(ClarifiedRequirement)

    messages = [
        SystemMessage(content=PLANNER_SYSTEM_PROMPT),
        HumanMessage(
            content=PLANNER_USER_PROMPT.format(
                user_input=user_input,
                extra_context=extra_context,
            )
        ),
    ]

    result: ClarifiedRequirement = structured_llm.invoke(messages)
    result_dict = result.model_dump()

    # 如果已经人工确认过，则不再进入澄清流程
    if state.get("human_clarification_confirmed", False):
        needs_clarification = False
    else:
        needs_clarification = result.needs_clarification

    logger.info(
        "Planner Agent 执行完成",
        extra={
            "node": "planner",
            "needs_clarification": needs_clarification,
            "open_questions_count": len(result.open_questions),
        },
    )

    return {
        "clarified_requirement": result_dict,
        "needs_human_clarification": needs_clarification,
        "current_node": "planner",
        "execution_logs": [
            {
                "node": "planner",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "needs_clarification": needs_clarification,
            }
        ],
    }
