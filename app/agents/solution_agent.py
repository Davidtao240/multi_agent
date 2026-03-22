"""Solution Agent —— 生成产品方案、PRD 草稿与功能模块。

基于 Planner 输出的需求澄清结果，生成完整的 PRD 文档。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_structured_llm
from app.core.logger import logger
from app.core.prompts import SOLUTION_SYSTEM_PROMPT, SOLUTION_USER_PROMPT
from app.graph.state import AgentState
from app.schemas.prd import PRDDocument


def solution_node(state: AgentState) -> dict:
    """Solution 节点：基于需求澄清结果生成 PRD 文档。"""
    logger.info("Solution Agent 开始执行", extra={"node": "solution"})

    clarified_req = state.get("clarified_requirement", {})
    human_feedback = state.get("human_feedback", "")
    review_result = state.get("review_result")

    extra_context = ""
    if human_feedback:
        extra_context += f"用户反馈：\n{human_feedback}\n\n"
    if review_result and not review_result.get("passed", False):
        suggestions = review_result.get("suggestions", [])
        issues = [
            i for i in review_result.get("issues", [])
            if i.get("target") == "solution"
        ]
        if suggestions or issues:
            extra_context += "评审修订建议：\n"
            for s in suggestions:
                extra_context += f"- {s}\n"
            for issue in issues:
                extra_context += f"- [{issue.get('severity')}] {issue.get('description')}: {issue.get('suggestion')}\n"

    structured_llm = get_structured_llm(PRDDocument, temperature=0.5)

    messages = [
        SystemMessage(content=SOLUTION_SYSTEM_PROMPT),
        HumanMessage(
            content=SOLUTION_USER_PROMPT.format(
                clarified_requirement=json.dumps(clarified_req, ensure_ascii=False, indent=2),
                extra_context=extra_context,
            )
        ),
    ]

    result: PRDDocument = structured_llm.invoke(messages)
    result_dict = result.model_dump()

    logger.info(
        "Solution Agent 执行完成",
        extra={
            "node": "solution",
            "feature_count": len(result.feature_modules),
        },
    )

    return {
        "prd_doc": result_dict,
        "current_node": "solution",
        "execution_logs": [
            {
                "node": "solution",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "feature_count": len(result.feature_modules),
            }
        ],
    }
