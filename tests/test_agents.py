"""Agent 单元测试 —— 使用 mock LLM 验证各节点逻辑。"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from app.schemas.requirement import ClarifiedRequirement
from app.schemas.prd import PRDDocument
from app.schemas.design import TechnicalDesign
from app.schemas.review import ReviewResult, ReviewTargetType


# ── Planner Agent 测试 ──────────────────────────────────────

class TestPlannerAgent:
    def _make_state(self, **overrides) -> dict:
        base = {
            "user_input": "我要做一个在线教育平台",
            "normalized_input": "开发一个在线教育平台，支持视频课程和直播教学",
        }
        base.update(overrides)
        return base

    @patch("app.agents.planner_agent.get_structured_llm")
    def test_planner_returns_structured_output(self, mock_get_llm):
        mock_result = ClarifiedRequirement(
            goal="开发在线教育平台",
            constraints=["预算有限"],
            target_audience="学生和教师",
            core_features=["视频课程", "直播教学", "作业管理"],
            open_questions=["是否需要支付功能？"],
            assumptions=["用户已有账号体系"],
            priority="high",
        )
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_result
        mock_get_llm.return_value = mock_llm

        from app.agents.planner_agent import planner_node

        state = self._make_state()
        result = planner_node(state)

        assert "clarified_requirement" in result
        assert result["clarified_requirement"]["goal"] == "开发在线教育平台"
        assert result["current_node"] == "planner"
        assert result["needs_human_clarification"] is False

    @patch("app.agents.planner_agent.get_structured_llm")
    def test_planner_triggers_clarification(self, mock_get_llm):
        mock_result = ClarifiedRequirement(
            goal="不明确的项目",
            constraints=[],
            target_audience="",
            core_features=[],  # 空 -> 触发澄清
            open_questions=["问题1", "问题2", "问题3", "问题4"],
            assumptions=[],
            priority="medium",
        )
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_result
        mock_get_llm.return_value = mock_llm

        from app.agents.planner_agent import planner_node

        result = planner_node(self._make_state())
        assert result["needs_human_clarification"] is True


# ── Solution Agent 测试 ─────────────────────────────────────

class TestSolutionAgent:
    @patch("app.agents.solution_agent.get_structured_llm")
    def test_solution_returns_prd(self, mock_get_llm):
        mock_result = PRDDocument(
            product_name="在线教育平台",
            positioning="面向 K12 的在线教育解决方案",
            user_stories=[],
            feature_modules=[],
            user_flows=[],
            non_functional_requirements=[],
            success_metrics=["月活 10 万"],
            out_of_scope=["线下教学"],
        )
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_result
        mock_get_llm.return_value = mock_llm

        from app.agents.solution_agent import solution_node

        state = {
            "clarified_requirement": {"goal": "开发教育平台"},
        }
        result = solution_node(state)

        assert "prd_doc" in result
        assert result["prd_doc"]["product_name"] == "在线教育平台"
        assert result["current_node"] == "solution"


# ── Engineer Agent 测试 ─────────────────────────────────────

class TestEngineerAgent:
    @patch("app.agents.engineer_agent.get_structured_llm")
    def test_engineer_returns_tech_design(self, mock_get_llm):
        from app.schemas.design import CodeScaffold, DBSchema

        mock_result = TechnicalDesign(
            architecture_overview="微服务架构",
            architecture_style="微服务",
            services=[],
            db_schema=DBSchema(),
            api_endpoints=[],
            tech_risks=[],
            code_scaffold=CodeScaffold(),
        )
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_result
        mock_get_llm.return_value = mock_llm

        from app.agents.engineer_agent import engineer_node

        state = {
            "prd_doc": {"product_name": "测试"},
            "clarified_requirement": {"goal": "测试"},
        }
        result = engineer_node(state)

        assert "technical_design" in result
        assert result["technical_design"]["architecture_overview"] == "微服务架构"
        assert "code_scaffold" in result


# ── Reviewer Agent 测试 ─────────────────────────────────────

class TestReviewerAgent:
    @patch("app.agents.reviewer_agent.get_structured_llm")
    def test_reviewer_pass(self, mock_get_llm):
        mock_result = ReviewResult(
            overall_score=8.5,
            prd_score=8.0,
            tech_score=9.0,
            issues=[],
            suggestions=["整体良好"],
            passed=True,
            reflow_target=ReviewTargetType.NONE,
            summary="评审通过",
        )
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_result
        mock_get_llm.return_value = mock_llm

        from app.agents.reviewer_agent import reviewer_node

        state = {
            "prd_doc": {},
            "technical_design": {},
            "clarified_requirement": {},
            "reflow_count": 0,
        }
        result = reviewer_node(state)

        assert result["review_result"]["passed"] is True
        assert result["reflow_count"] == 0

    @patch("app.agents.reviewer_agent.get_structured_llm")
    def test_reviewer_reflow_to_solution(self, mock_get_llm):
        mock_result = ReviewResult(
            overall_score=4.0,
            prd_score=3.0,
            tech_score=5.0,
            issues=[],
            suggestions=["PRD 需要完善"],
            passed=False,
            reflow_target=ReviewTargetType.SOLUTION,
            summary="PRD 缺陷较大",
        )
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_result
        mock_get_llm.return_value = mock_llm

        from app.agents.reviewer_agent import reviewer_node

        state = {
            "prd_doc": {},
            "technical_design": {},
            "clarified_requirement": {},
            "reflow_count": 0,
        }
        result = reviewer_node(state)

        assert result["review_result"]["passed"] is False
        assert result["review_result"]["reflow_target"] == "solution"
        assert result["reflow_count"] == 1
