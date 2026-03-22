"""API 接口测试。"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_health(self, client):
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


class TestTaskEndpoints:
    @pytest.mark.asyncio
    async def test_create_task_empty_input(self, client):
        """空输入应返回 422。"""
        resp = await client.post("/tasks", json={"user_input": ""})
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_get_nonexistent_task(self, client):
        """不存在的任务应返回 404。"""
        resp = await client.get("/tasks/nonexistent")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_get_result_nonexistent(self, client):
        """不存在的任务获取结果应返回 404。"""
        resp = await client.get("/tasks/nonexistent/result")
        assert resp.status_code == 404
