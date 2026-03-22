"""Engineer Agent —— 生成技术设计、DB Schema、API 与代码骨架。

基于 PRD 文档和需求澄清结果，产出完整的技术设计方案。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_structured_llm
from app.core.logger import logger
from app.core.prompts import ENGINEER_SYSTEM_PROMPT, ENGINEER_USER_PROMPT
from app.graph.state import AgentState
from app.schemas.design import TechnicalDesign


def engineer_node(state: AgentState) -> dict:
    """Engineer 节点：基于 PRD 生成技术设计方案。"""
    logger.info("Engineer Agent 开始执行", extra={"node": "engineer"})

    prd_doc = state.get("prd_doc", {})
    clarified_req = state.get("clarified_requirement", {})
    review_result = state.get("review_result")

    extra_context = ""
    if review_result and not review_result.get("passed", False):
        issues = [
            i for i in review_result.get("issues", [])
            if i.get("target") == "engineer"
        ]
        suggestions = review_result.get("suggestions", [])
        if suggestions or issues:
            extra_context += "评审修订建议：\n"
            for s in suggestions:
                extra_context += f"- {s}\n"
            for issue in issues:
                extra_context += f"- [{issue.get('severity')}] {issue.get('description')}: {issue.get('suggestion')}\n"

    structured_llm = get_structured_llm(TechnicalDesign)

    messages = [
        SystemMessage(content=ENGINEER_SYSTEM_PROMPT),
        HumanMessage(
            content=ENGINEER_USER_PROMPT.format(
                prd_doc=json.dumps(prd_doc, ensure_ascii=False, indent=2),
                clarified_requirement=json.dumps(clarified_req, ensure_ascii=False, indent=2),
                extra_context=extra_context,
            )
        ),
    ]

    result: TechnicalDesign = structured_llm.invoke(messages)
    result_dict = result.model_dump()

    logger.info(
        "Engineer Agent 执行完成",
        extra={
            "node": "engineer",
            "api_count": len(result.api_endpoints),
            "table_count": len(result.db_schema.tables),
        },
    )

    return {
        "technical_design": result_dict,
        "code_scaffold": result.code_scaffold.model_dump(),
        "current_node": "engineer",
        "execution_logs": [
            {
                "node": "engineer",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "api_count": len(result.api_endpoints),
                "table_count": len(result.db_schema.tables),
            }
        ],
    }
