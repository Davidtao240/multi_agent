"""Engineer Agent —— 生成技术设计、DB Schema、API 与代码骨架。

基于 PRD 文档和需求澄清结果，产出完整的技术设计方案。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_structured_llm
from app.core.logger import logger
from app.core.config import get_settings
from app.core.prompts import ENGINEER_SYSTEM_PROMPT, ENGINEER_USER_PROMPT
from app.graph.state import AgentState
from app.schemas.design import TechnicalDesign
from app.storage.repo_memory import search_memory_sync
from app.tools.coverage_metrics import (
    repair_feature_mappings,
    score_api_feature_coverage,
    score_db_feature_coverage,
    score_prd_tech_coverage,
)


def engineer_node(state: AgentState) -> dict:
    """Engineer 节点：基于 PRD 生成技术设计方案。"""
    logger.info("Engineer Agent 开始执行", extra={"node": "engineer"})

    prd_doc = state.get("prd_doc", {})
    clarified_req = state.get("clarified_requirement", {})
    review_result = state.get("review_result")
    metadata = state.get("metadata", {}) or {}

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

    memory_hits = []
    memory_context = ""
    if _memory_enabled(metadata):
        memory_query = _build_memory_query(prd_doc, clarified_req, metadata)
        memory_hits = search_memory_sync(
            memory_query,
            top_k=get_settings().memory_top_k,
            memory_types=["case", "architecture_pattern", "review"],
        )
        memory_context = _format_memory_context(memory_hits)

    structured_llm = get_structured_llm(TechnicalDesign)

    messages = [
        SystemMessage(content=ENGINEER_SYSTEM_PROMPT),
        HumanMessage(
            content=ENGINEER_USER_PROMPT.format(
                prd_doc=json.dumps(prd_doc, ensure_ascii=False, indent=2),
                clarified_requirement=json.dumps(clarified_req, ensure_ascii=False, indent=2),
                extra_context=extra_context,
                memory_context=memory_context,
            )
        ),
    ]

    result: TechnicalDesign = structured_llm.invoke(messages)
    result_dict = result.model_dump()
    raw_prd_tech_coverage = score_prd_tech_coverage(prd_doc, result_dict)
    raw_api_coverage = score_api_feature_coverage(prd_doc, result_dict)
    raw_db_coverage = score_db_feature_coverage(prd_doc, result_dict)
    result_dict, coverage_repair = repair_feature_mappings(prd_doc, result_dict)
    code_scaffold = result_dict.get("code_scaffold", result.code_scaffold.model_dump())
    api_count = len(result_dict.get("api_endpoints") or [])
    table_count = len((result_dict.get("db_schema") or {}).get("tables") or [])

    logger.info(
        "Engineer Agent 执行完成",
        extra={
            "node": "engineer",
            "api_count": api_count,
            "table_count": table_count,
            "coverage_repair_api_count": len(coverage_repair["api"]),
            "coverage_repair_db_count": len(coverage_repair["db"]),
        },
    )

    return {
        "technical_design": result_dict,
        "code_scaffold": code_scaffold,
        "current_node": "engineer",
        "execution_logs": [
            {
                "node": "engineer",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "api_count": api_count,
                "table_count": table_count,
                "memory_hit_count": len(memory_hits),
                "coverage_repair": coverage_repair,
            }
        ],
        "memory_hits": memory_hits,
        "metadata": {
            **metadata,
            "memory_context_used": bool(memory_context),
            "memory_hit_count": len(memory_hits),
            "raw_prd_tech_coverage_rate": raw_prd_tech_coverage,
            "raw_api_feature_coverage_rate": raw_api_coverage,
            "raw_db_feature_coverage_rate": raw_db_coverage,
            "coverage_repair_applied": bool(coverage_repair["api"] or coverage_repair["db"]),
            "coverage_repair": coverage_repair,
            "retrieved_case_similarity": max(
                [float(item.get("score") or 0) for item in memory_hits],
                default=None,
            ),
        },
    }


def _memory_enabled(metadata: dict) -> bool:
    if "memory_enabled" in metadata:
        return bool(metadata.get("memory_enabled"))
    return bool(get_settings().memory_enabled)


def _build_memory_query(prd_doc: dict, clarified_req: dict, metadata: dict) -> str:
    feature_parts = []
    for module in prd_doc.get("feature_modules") or []:
        if not isinstance(module, dict):
            continue
        feature_parts.append(str(module.get("name") or ""))
        feature_parts.extend(str(item) for item in module.get("sub_features") or [])
    return " ".join(
        part
        for part in [
            str(metadata.get("domain") or ""),
            str(clarified_req.get("goal") or ""),
            " ".join(str(item) for item in clarified_req.get("core_features") or []),
            str(prd_doc.get("product_name") or ""),
            " ".join(feature_parts),
        ]
        if part
    )


def _format_memory_context(memory_hits: list[dict]) -> str:
    if not memory_hits:
        return ""
    settings = get_settings()
    max_context_chars = max(0, settings.memory_context_max_chars)
    max_item_chars = max(0, settings.memory_item_max_chars)
    lines = []
    for index, item in enumerate(memory_hits, start=1):
        metadata = item.get("metadata") or {}
        content = _truncate_text(str(item.get("content", "")), max_item_chars)
        lines.append(
            f"{index}. [{metadata.get('memory_type', 'memory')} score={item.get('score')}] "
            f"{content}"
        )
    return _truncate_text("\n".join(lines), max_context_chars)


def _truncate_text(value: str, max_chars: int) -> str:
    value = value.strip()
    if max_chars <= 0 or len(value) <= max_chars:
        return value
    return value[:max_chars].rstrip() + "\n...[memory truncated]"
