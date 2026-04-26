from __future__ import annotations

import uuid
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from langgraph.graph import END, START, StateGraph

from app.graph.checkpoints import PersistentMemorySaver
from app.storage import repo_task


def test_persistent_checkpointer_survives_rebuild():
    checkpoint_path = Path("data/checkpoints") / f"test_{uuid.uuid4().hex}.sqlite"
    saver = PersistentMemorySaver(checkpoint_path)

    builder = StateGraph(dict)
    builder.add_node("mark", lambda state: {"value": state.get("value", 0) + 1})
    builder.add_edge(START, "mark")
    builder.add_edge("mark", END)
    graph = builder.compile(checkpointer=saver)
    config = {"configurable": {"thread_id": f"thread_{uuid.uuid4().hex}"}}

    graph.invoke({"value": 1}, config=config)

    rebuilt = PersistentMemorySaver(checkpoint_path)
    assert rebuilt.get_tuple(config) is not None


@pytest.mark.asyncio
@patch("app.api.routes_task.enqueue_start", new_callable=AsyncMock)
async def test_create_task_returns_queued_without_sync_graph(mock_enqueue_start):
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/tasks", json={"user_input": "build a small CRM"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "queued"
    assert body["task_submit_latency_ms"] is not None
    mock_enqueue_start.assert_awaited_once()

    task = await repo_task.get_task(body["task_id"])
    assert task is not None
    assert task["status"] == "queued"
    assert task["state_snapshot"]["metadata"]["metrics"]["task_submit_latency_ms"] is not None


@pytest.mark.asyncio
@patch("app.api.routes_task.has_checkpoint", return_value=True)
@patch("app.api.routes_task.enqueue_resume", new_callable=AsyncMock)
async def test_feedback_resume_rebuilds_config_from_task_id(mock_enqueue_resume, _mock_has_checkpoint):
    from app.main import app

    task_id = await repo_task.create_task("needs approval")
    await repo_task.update_task(
        task_id,
        status="waiting_human",
        current_node="human_approval",
        state_snapshot={"current_node": "human_approval", "metadata": {"metrics": {}}},
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            f"/tasks/{task_id}/feedback",
            json={"feedback": "approved", "approved": True},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    mock_enqueue_resume.assert_awaited_once()

    task = await repo_task.get_task(task_id)
    assert task is not None
    assert task["status"] == "queued"
    assert task["state_snapshot"]["metadata"]["metrics"]["resume_requested"] is True


@pytest.mark.asyncio
async def test_empty_graph_state_does_not_mark_checkpoint_recovered():
    from app.api import routes_task
    from app.main import app

    class EmptyState:
        values = {}
        tasks = ()
        next = ()
        created_at = None

    class EmptyGraph:
        def get_state(self, _config):
            return EmptyState()

    task_id = await repo_task.create_task("queued without checkpoint")
    await repo_task.update_task(
        task_id,
        status="queued",
        current_node="queued",
        state_snapshot={"metadata": {"metrics": {}}},
    )

    original_get_graph = routes_task.get_graph
    original_has_checkpoint = routes_task.has_checkpoint
    routes_task.get_graph = lambda: EmptyGraph()
    routes_task.has_checkpoint = lambda _task_id: False
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(f"/tasks/{task_id}")
    finally:
        routes_task.get_graph = original_get_graph
        routes_task.has_checkpoint = original_has_checkpoint

    assert response.status_code == 200
    assert response.json()["metrics"]["checkpoint_recovered"] is False


@pytest.mark.asyncio
async def test_enqueue_start_does_not_run_recovery_scan(monkeypatch):
    from app.core import task_queue

    calls = {"recover": 0}

    async def fake_recover():
        calls["recover"] += 1
        return {}

    class DummyQueue:
        def __init__(self):
            self.items = []

        async def put(self, item):
            self.items.append(item)

    class DummyWorker:
        def done(self):
            return False

    monkeypatch.setattr(task_queue, "_queue", DummyQueue())
    monkeypatch.setattr(task_queue, "_worker_task", DummyWorker())
    monkeypatch.setattr(task_queue, "recover_pending_tasks", fake_recover)

    await task_queue.enqueue_start("task-x", {"task_id": "task-x"})

    assert calls["recover"] == 0
    assert len(task_queue._queue.items) == 1
