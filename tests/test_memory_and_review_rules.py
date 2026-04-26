from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from app.agents.reviewer_agent import _apply_rule_based_adjustment
from app.schemas.design import CodeScaffold, DBSchema, TechnicalDesign
from app.schemas.review import ReviewResult, ReviewTargetType
from app.storage.memory_chroma import ChromaMemoryStore
from app.tools.coverage_metrics import (
    repair_feature_mappings,
    score_api_feature_coverage,
    score_db_feature_coverage,
)
from eval.metrics import validate_schemas
from eval.run_eval import _fast_review_node


def test_memory_save_and_search_fallback(monkeypatch):
    monkeypatch.setenv("DISABLE_CHROMA_MEMORY", "true")
    store = ChromaMemoryStore(persist_dir=Path("data/chroma_test_unused"))

    store.save(
        "Payment feature maps to PaymentService, /payments APIs, payment_orders table.",
        metadata={"memory_type": "architecture_pattern", "source": "test"},
    )

    results = store.search("payment api table", top_k=1)

    assert results
    assert "PaymentService" in results[0]["content"]
    assert results[0]["metadata"]["memory_type"] == "architecture_pattern"


def test_memory_unavailable_fallback_does_not_crash(monkeypatch):
    monkeypatch.setenv("DISABLE_CHROMA_MEMORY", "true")
    store = ChromaMemoryStore(persist_dir=Path("data/chroma_test_unused"))

    results = store.search("healthcare audit privacy", top_k=2)

    assert isinstance(results, list)


@patch("app.agents.engineer_agent.search_memory_sync")
@patch("app.agents.engineer_agent.get_structured_llm")
def test_engineer_receives_memory_context(mock_get_llm, mock_search):
    from app.agents.engineer_agent import engineer_node

    mock_search.return_value = [
        {
            "content": "Orders require /orders APIs and orders table.",
            "metadata": {"memory_type": "architecture_pattern"},
            "score": 0.9,
            "source": "test",
        }
    ]
    mock_result = TechnicalDesign(
        architecture_overview="service architecture",
        architecture_style="modular",
        services=[],
        db_schema=DBSchema(),
        api_endpoints=[],
        tech_risks=[],
        code_scaffold=CodeScaffold(),
    )
    mock_llm = MagicMock()
    mock_llm.invoke.return_value = mock_result
    mock_get_llm.return_value = mock_llm

    result = engineer_node(
        {
            "prd_doc": {
                "product_name": "Order System",
                "feature_modules": [{"name": "Order Management", "sub_features": ["Create order"]}],
            },
            "clarified_requirement": {"goal": "Build order workflow"},
            "metadata": {"memory_enabled": True},
        }
    )

    prompt = mock_llm.invoke.call_args.args[0][1].content
    assert "Orders require /orders APIs" in prompt
    assert result["metadata"]["memory_context_used"] is True


def test_reviewer_rule_adjustment_flags_missing_api_db_mapping():
    review = ReviewResult(
        overall_score=8.5,
        prd_score=8.0,
        tech_score=8.0,
        issues=[],
        suggestions=[],
        passed=True,
        reflow_target=ReviewTargetType.NONE,
        summary="looks good",
    ).model_dump()
    prd = {
        "feature_modules": [
            {"name": "Payment", "description": "pay order", "sub_features": ["refund"]},
            {"name": "Inventory", "description": "stock reservation", "sub_features": ["reserve stock"]},
        ]
    }
    design = {
        "api_endpoints": [
            {"method": "GET", "path": "/users", "description": "user profile"}
        ],
        "db_schema": {"tables": [{"table_name": "users", "description": "users"}]},
    }

    adjusted = _apply_rule_based_adjustment(review, prd, design)

    assert adjusted["passed"] is False
    assert adjusted["reflow_target"] == ReviewTargetType.ENGINEER
    assert adjusted["overall_score"] <= 6.5
    assert any("missing API mapping" in issue["description"] for issue in adjusted["issues"])
    assert any("missing DB schema mapping" in issue["description"] for issue in adjusted["issues"])


def test_repair_feature_mappings_adds_traceable_api_and_db_entries():
    prd = {
        "feature_modules": [
            {"name": "直播教学", "description": "实时课堂互动", "sub_features": ["连麦互动"]},
            {"name": "作业提交", "description": "学生提交作业", "sub_features": ["批改反馈"]},
        ]
    }
    design = {
        "architecture_overview": "modular service",
        "architecture_style": "modular",
        "services": [],
        "api_endpoints": [],
        "db_schema": {"database_type": "PostgreSQL", "tables": [], "relationships": []},
        "tech_risks": [],
        "code_scaffold": {"directory_structure": [], "key_files": [], "dependencies": []},
    }

    repaired, added = repair_feature_mappings(prd, design)

    assert added == {"api": ["直播教学", "作业提交"], "db": ["直播教学", "作业提交"]}
    assert score_api_feature_coverage(prd, repaired) == 1.0
    assert score_db_feature_coverage(prd, repaired) == 1.0
    assert repaired["api_endpoints"][0]["related_features"] == ["直播教学"]
    assert repaired["db_schema"]["tables"][0]["related_features"] == ["直播教学"]


def test_fast_review_node_returns_schema_valid_review_result():
    state = {
        "clarified_requirement": {
            "goal": "Build an order workflow",
            "constraints": [],
            "target_audience": "operators",
            "core_features": ["Payment"],
            "open_questions": [],
            "assumptions": [],
            "priority": "medium",
        },
        "prd_doc": {
            "product_name": "Order System",
            "positioning": "Internal order workflow",
            "user_stories": [
                {"role": "operator", "action": "manage payments", "benefit": "close orders"},
                {"role": "admin", "action": "audit payments", "benefit": "reduce risk"},
            ],
            "feature_modules": [
                {
                    "name": "Payment",
                    "description": "Pay order and refund",
                    "priority": "P0",
                    "sub_features": ["refund"],
                }
            ],
            "user_flows": [{"name": "pay order", "steps": ["create", "pay"]}],
            "non_functional_requirements": [
                {"category": "performance", "description": "fast response", "metric": "p95 < 1s"},
                {"category": "security", "description": "role based access control", "metric": "rbac"},
            ],
            "success_metrics": ["payment success rate", "refund completion rate"],
            "out_of_scope": [],
        },
        "technical_design": {
            "architecture_overview": "Payment service with audit logging and monitoring.",
            "architecture_style": "modular",
            "services": [
                {
                    "name": "PaymentService",
                    "responsibility": "Payment and refund workflow",
                    "tech_stack": ["FastAPI"],
                },
                {
                    "name": "AuditService",
                    "responsibility": "Audit logs and observability",
                    "tech_stack": ["PostgreSQL"],
                },
            ],
            "db_schema": {
                "database_type": "PostgreSQL",
                "tables": [
                    {
                        "table_name": "payments",
                        "description": "Persists Payment feature refunds and order payment status.",
                        "columns": [{"name": "id", "type": "uuid", "nullable": False, "description": "id"}],
                        "indexes": ["idx_payments_status"],
                        "related_features": ["Payment"],
                    }
                ],
                "relationships": [],
            },
            "api_endpoints": [
                {
                    "method": "POST",
                    "path": "/payments",
                    "description": "Covers Payment feature payment and refund workflow.",
                    "request_body": "payment payload",
                    "response_body": "payment result",
                    "auth_required": True,
                    "related_features": ["Payment"],
                }
            ],
            "tech_risks": [
                {
                    "risk": "duplicate payment",
                    "impact": "high",
                    "mitigation": "Use idempotency keys and audit reconciliation.",
                }
            ],
            "code_scaffold": {
                "directory_structure": ["app/services/payment.py"],
                "key_files": [{"path": "app/services/payment.py", "purpose": "payment", "skeleton": "class PaymentService"}],
                "dependencies": ["fastapi"],
            },
        },
        "metadata": {},
    }

    result = _fast_review_node(state)
    state.update(result)

    assert result["review_result"]["passed"] is True
    assert result["metadata"]["fast_review_used"] is True
    assert validate_schemas(state).review_valid is True
