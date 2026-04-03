"""Orchestrator Agent —— 输入规范化、人工交互节点、打包输出。

包含不需要独立 LLM 调用的流程控制节点：
- input_normalize: 输入规范化
- human_clarification: 人工澄清（使用 interrupt）
- human_approval: 人工审批（使用 interrupt）
- package_output: 最终交付包打包
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt

from app.core.llm import get_llm
from app.core.logger import logger
from app.core.prompts import INPUT_NORMALIZE_PROMPT
from app.graph.state import AgentState


def input_normalize_node(state: AgentState) -> dict:
    """输入规范化节点：清理和规范化用户输入。"""
    logger.info("Input Normalize 开始执行", extra={"node": "input_normalize"})

    raw_input = state.get("user_input", "")
    if not raw_input.strip():
        return {
            "normalized_input": "",
            "current_node": "input_normalize",
            "error_message": "用户输入为空",
        }

    llm = get_llm(temperature=0.1)
    messages = [
        HumanMessage(
            content=INPUT_NORMALIZE_PROMPT.format(raw_input=raw_input)
        ),
    ]
    response = llm.invoke(messages)
    normalized = response.content.strip()

    logger.info(
        "Input Normalize 执行完成",
        extra={"node": "input_normalize"},
    )

    return {
        "normalized_input": normalized,
        "current_node": "input_normalize",
        "execution_logs": [
            {
                "node": "input_normalize",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ],
    }


def human_clarification_node(state: AgentState) -> dict:
    """人工澄清节点：通过 interrupt 暂停等待用户补充信息。"""
    logger.info("Human Clarification 等待用户输入", extra={"node": "human_clarification"})

    clarified_req = state.get("clarified_requirement", {})
    open_questions = clarified_req.get("open_questions", [])

    # 使用 LangGraph 1.0 interrupt 暂停执行
    human_input = interrupt({
        "type": "clarification",
        "message": "需求存在待澄清的问题，请补充信息：",
        "open_questions": open_questions,
    })

    logger.info(
        "Human Clarification 收到用户反馈",
        extra={"node": "human_clarification"},
    )

    return {
        "human_feedback": human_input if isinstance(human_input, str) else json.dumps(human_input, ensure_ascii=False),
        "needs_human_clarification": False,
        "human_clarification_confirmed": True,
        "current_node": "human_clarification",
        "execution_logs": [
            {
                "node": "human_clarification",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "received_feedback",
            }
        ],
    }


def human_approval_node(state: AgentState) -> dict:
    """人工审批节点：通过 interrupt 暂停等待人工审批。"""
    logger.info("Human Approval 等待人工审批", extra={"node": "human_approval"})

    review_result = state.get("review_result", {})
    prd_doc = state.get("prd_doc", {})
    technical_design = state.get("technical_design", {})

    # 使用 LangGraph 1.0 interrupt 暂停执行
    approval = interrupt({
        "type": "approval",
        "message": "请审批以下交付产物：",
        "review_summary": review_result.get("summary", ""),
        "overall_score": review_result.get("overall_score", 0),
        "passed": review_result.get("passed", False),
    })

    approved = False
    feedback = ""
    if isinstance(approval, dict):
        approved = approval.get("approved", False)
        feedback = approval.get("feedback", "")
    elif isinstance(approval, bool):
        approved = approval
    elif isinstance(approval, str):
        approved = approval.lower() in ("yes", "true", "approve", "approved", "通过", "批准")
        feedback = approval

    logger.info(
        "Human Approval 收到审批结果",
        extra={"node": "human_approval", "approved": approved},
    )

    return {
        "human_approved": approved,
        "human_feedback": feedback,
        "current_node": "human_approval",
        "execution_logs": [
            {
                "node": "human_approval",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "approved": approved,
            }
        ],
    }


def package_output_node(state: AgentState) -> dict:
    """打包输出节点：汇总所有产物生成最终交付包。"""
    logger.info("Package Output 开始打包", extra={"node": "package_output"})

    final_output = {
        "clarified_requirement": state.get("clarified_requirement", {}),
        "prd_doc": state.get("prd_doc", {}),
        "technical_design": state.get("technical_design", {}),
        "code_scaffold": state.get("code_scaffold", {}),
        "review_result": state.get("review_result", {}),
        "metadata": {
            "task_id": state.get("task_id", ""),
            "reflow_count": state.get("reflow_count", 0),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
    }

    logger.info(
        "Package Output 打包完成",
        extra={"node": "package_output"},
    )

    return {
        "current_node": "package_output",
        "next_action": "completed",
        "metadata": final_output["metadata"],
        "execution_logs": [
            {
                "node": "package_output",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "packaged",
            }
        ],
    }
