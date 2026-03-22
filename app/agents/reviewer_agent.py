"""Reviewer Agent —— 检查一致性、完整性与可实现性。

对 PRD 和技术设计进行全面评审，决定是否通过或需要回流。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_structured_llm
from app.core.logger import logger
from app.core.prompts import REVIEWER_SYSTEM_PROMPT, REVIEWER_USER_PROMPT
from app.graph.state import AgentState
from app.schemas.review import ReviewResult


def reviewer_node(state: AgentState) -> dict:
    """Reviewer 节点：评审 PRD 和技术设计。"""
    logger.info("Reviewer Agent 开始执行", extra={"node": "reviewer"})

    prd_doc = state.get("prd_doc", {})
    technical_design = state.get("technical_design", {})
    clarified_req = state.get("clarified_requirement", {})

    extra_context = ""

    structured_llm = get_structured_llm(ReviewResult)

    messages = [
        SystemMessage(content=REVIEWER_SYSTEM_PROMPT),
        HumanMessage(
            content=REVIEWER_USER_PROMPT.format(
                prd_doc=json.dumps(prd_doc, ensure_ascii=False, indent=2),
                technical_design=json.dumps(technical_design, ensure_ascii=False, indent=2),
                clarified_requirement=json.dumps(clarified_req, ensure_ascii=False, indent=2),
                extra_context=extra_context,
            )
        ),
    ]

    result: ReviewResult = structured_llm.invoke(messages)
    result_dict = result.model_dump()

    # 如果未通过且需要回流，增加回流计数
    reflow_count = state.get("reflow_count", 0)
    if not result.passed and result.reflow_target.value != "none":
        reflow_count += 1

    logger.info(
        "Reviewer Agent 执行完成",
        extra={
            "node": "reviewer",
            "passed": result.passed,
            "overall_score": result.overall_score,
            "reflow_target": result.reflow_target.value,
            "reflow_count": reflow_count,
        },
    )

    return {
        "review_result": result_dict,
        "reflow_count": reflow_count,
        "current_node": "reviewer",
        "execution_logs": [
            {
                "node": "reviewer",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "passed": result.passed,
                "overall_score": result.overall_score,
                "reflow_target": result.reflow_target.value,
            }
        ],
    }
