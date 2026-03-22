"""Graph 路由逻辑测试 + 工作流构建测试。"""

from __future__ import annotations

import pytest

from app.graph.router import (
    route_after_planner,
    route_after_reviewer,
    route_after_human_approval,
)


class TestRouteAfterPlanner:
    def test_needs_clarification(self):
        state = {"needs_human_clarification": True}
        assert route_after_planner(state) == "human_clarification"

    def test_no_clarification(self):
        state = {"needs_human_clarification": False}
        assert route_after_planner(state) == "solution"

    def test_missing_key(self):
        state = {}
        assert route_after_planner(state) == "solution"


class TestRouteAfterReviewer:
    def test_passed(self):
        state = {"review_result": {"passed": True}}
        assert route_after_reviewer(state) == "human_approval"

    def test_reflow_to_solution(self):
        state = {
            "review_result": {"passed": False, "reflow_target": "solution"},
            "reflow_count": 0,
            "max_reflow_count": 2,
        }
        assert route_after_reviewer(state) == "solution"

    def test_reflow_to_engineer(self):
        state = {
            "review_result": {"passed": False, "reflow_target": "engineer"},
            "reflow_count": 1,
            "max_reflow_count": 2,
        }
        assert route_after_reviewer(state) == "engineer"

    def test_reflow_exceeded(self):
        state = {
            "review_result": {"passed": False, "reflow_target": "solution"},
            "reflow_count": 2,
            "max_reflow_count": 2,
        }
        assert route_after_reviewer(state) == "human_approval"

    def test_no_review_result(self):
        state = {}
        assert route_after_reviewer(state) == "human_approval"

    def test_no_reflow_target(self):
        state = {
            "review_result": {"passed": False, "reflow_target": "none"},
            "reflow_count": 0,
            "max_reflow_count": 2,
        }
        assert route_after_reviewer(state) == "human_approval"


class TestRouteAfterHumanApproval:
    def test_approved(self):
        state = {"human_approved": True}
        assert route_after_human_approval(state) == "package_output"

    def test_rejected(self):
        state = {"human_approved": False}
        assert route_after_human_approval(state) == "solution"

    def test_missing_key(self):
        state = {}
        assert route_after_human_approval(state) == "solution"


class TestGraphBuild:
    def test_graph_compiles(self):
        """验证 graph 能正常编译。"""
        from app.graph.builder import build_graph

        graph = build_graph()
        assert graph is not None

    def test_graph_has_nodes(self):
        """验证 graph 包含所有预期节点。"""
        from app.graph.builder import build_graph

        graph = build_graph()
        # CompiledGraph 的 nodes 属性包含节点映射
        node_names = set(graph.nodes.keys()) if hasattr(graph, 'nodes') else set()
        expected = {
            "input_normalize", "planner", "human_clarification",
            "solution", "engineer", "reviewer",
            "human_approval", "package_output",
        }
        # LangGraph 可能添加 __start__ / __end__ 等内部节点
        assert expected.issubset(node_names), f"缺少节点: {expected - node_names}"
