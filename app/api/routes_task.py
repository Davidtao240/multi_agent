"""FastAPI 任务路由。

提供 4 个核心 API 端点：
- POST /tasks          创建任务
- GET  /tasks/{id}     查看任务状态
- POST /tasks/{id}/feedback  提交人工反馈
- GET  /tasks/{id}/result    获取最终交付包
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.core.logger import logger
from app.graph.builder import get_graph
from app.storage import repo_task
from app.storage.db import init_db
from app.tools.export_tool import export_deliverable

router = APIRouter(prefix="/tasks", tags=["tasks"])

# ── 请求/响应模型 ──────────────────────────────────────────


class CreateTaskRequest(BaseModel):
    user_input: str = Field(..., min_length=1, description="用户原始需求")


class CreateTaskResponse(BaseModel):
    task_id: str
    status: str
    message: str


class FeedbackRequest(BaseModel):
    feedback: str = Field("", description="反馈内容")
    approved: bool | None = Field(None, description="审批结果（仅审批节点）")


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    current_node: str
    reflow_count: int
    interrupt_info: dict | None = None
    clarified_requirement: dict | None = None
    user_input: str = ""
    review_result: dict | None = None
    prd_doc: dict | None = None
    technical_design: dict | None = None


# ── 存储运行中任务的 thread 配置 ──────────────────────────
_task_configs: dict[str, dict] = {}


@router.on_event("startup")
async def startup():
    await init_db()


@router.get("")
async def list_tasks_endpoint(limit: int = 50, offset: int = 0):
    """列出历史任务。"""
    tasks = await repo_task.list_tasks(limit=limit, offset=offset)
    return tasks


@router.post("", response_model=CreateTaskResponse)
async def create_task(req: CreateTaskRequest):
    """创建新任务并启动工作流。"""
    task_id = await repo_task.create_task(req.user_input)
    logger.info(f"创建任务: {task_id}")

    graph = get_graph()
    config = {"configurable": {"thread_id": task_id}}
    _task_configs[task_id] = config

    initial_state = {
        "user_input": req.user_input,
        "task_id": task_id,
        "max_reflow_count": 2,
    }

    try:
        result = graph.invoke(initial_state, config=config)
    except Exception as e:
        logger.error(f"工作流启动异常: {e}", extra={"task_id": task_id})
        await repo_task.update_task(task_id, status="error")
        raise HTTPException(status_code=500, detail=str(e))

    # 检查是否有 interrupt（人工交互点）
    interrupt_info = _extract_interrupt(result)
    status = "waiting_human" if interrupt_info else "completed"

    state_snapshot = _safe_serialize(result)
    await repo_task.update_task(
        task_id,
        status=status,
        current_node=result.get("current_node", ""),
        state_snapshot=state_snapshot,
        reflow_count=result.get("reflow_count", 0),
    )

    if status == "completed":
        await repo_task.update_task(task_id, result=state_snapshot)

    return CreateTaskResponse(
        task_id=task_id,
        status=status,
        message="任务已创建" + ("，等待人工操作" if interrupt_info else "，已完成"),
    )


@router.get("/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """查看任务当前状态。"""
    task = await repo_task.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    # 检查 graph 中是否有 pending interrupt
    interrupt_info = None
    config = _task_configs.get(task_id)
    if config:
        try:
            graph = get_graph()
            graph_state = graph.get_state(config)
            if hasattr(graph_state, "tasks") and graph_state.tasks:
                interrupt_info = {"pending_interrupts": len(graph_state.tasks)}
            # LangGraph 1.0: 通过 __interrupt__ 获取中断信息
            values = graph_state.values if hasattr(graph_state, "values") else {}
            if "__interrupt__" in (values if isinstance(values, dict) else {}):
                interrupt_info = values["__interrupt__"]
        except Exception:
            pass

    # 从 state_snapshot 中获取各类数据
    state_snapshot = task.get("state_snapshot") or {}
    clarified_req = state_snapshot.get("clarified_requirement")
    review_result = state_snapshot.get("review_result")
    prd_doc = state_snapshot.get("prd_doc")
    technical_design = state_snapshot.get("technical_design")

    return TaskStatusResponse(
        task_id=task["task_id"],
        status=task["status"],
        current_node=task["current_node"],
        reflow_count=task["reflow_count"],
        interrupt_info=interrupt_info,
        clarified_requirement=clarified_req,
        user_input=task.get("user_input", ""),
        review_result=review_result,
        prd_doc=prd_doc,
        technical_design=technical_design,
    )


@router.post("/{task_id}/feedback")
async def submit_feedback(task_id: str, req: FeedbackRequest):
    """提交人工反馈（澄清或审批）。"""
    task = await repo_task.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    config = _task_configs.get(task_id)
    if config is None:
        raise HTTPException(status_code=400, detail="任务未在运行中或已过期")

    # 保存反馈记录
    await repo_task.save_feedback(
        task_id,
        content=req.feedback,
        node=task["current_node"],
        feedback_type="approval" if req.approved is not None else "clarification",
    )

    graph = get_graph()

    # 构造 resume 数据
    if req.approved is not None:
        resume_data = {"approved": req.approved, "feedback": req.feedback}
    else:
        resume_data = req.feedback

    try:
        # LangGraph 1.0: 使用 Command(resume=...) 恢复执行
        result = graph.invoke(Command(resume=resume_data), config=config)
    except Exception as e:
        logger.error(f"恢复工作流异常: {e}", extra={"task_id": task_id})
        raise HTTPException(status_code=500, detail=str(e))

    interrupt_info = _extract_interrupt(result)
    status = "waiting_human" if interrupt_info else "completed"

    state_snapshot = _safe_serialize(result)
    await repo_task.update_task(
        task_id,
        status=status,
        current_node=result.get("current_node", ""),
        state_snapshot=state_snapshot,
        reflow_count=result.get("reflow_count", 0),
    )

    if status == "completed":
        await repo_task.update_task(task_id, result=state_snapshot)

    return {
        "task_id": task_id,
        "status": status,
        "current_node": result.get("current_node", ""),
        "message": "已恢复执行" + ("，等待下一步人工操作" if interrupt_info else "，已完成"),
    }


@router.get("/{task_id}/result")
async def get_task_result(task_id: str):
    """获取最终交付包。"""
    task = await repo_task.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    result_data = task.get("result", {})
    if not result_data or task["status"] != "completed":
        raise HTTPException(status_code=400, detail="任务尚未完成")

    # 导出文件
    try:
        exported = export_deliverable(result_data, task_id)
    except Exception as e:
        logger.error(f"导出失败: {e}", extra={"task_id": task_id})
        exported = {}

    return {
        "task_id": task_id,
        "deliverable": result_data,
        "exported_files": exported,
    }


# ── 辅助函数 ──────────────────────────────────────────────


def _extract_interrupt(result: Any) -> dict | None:
    """从 graph invoke 结果中提取 interrupt 信息。"""
    if isinstance(result, dict) and "__interrupt__" in result:
        return result["__interrupt__"]
    return None


def _safe_serialize(data: Any) -> dict:
    """安全序列化状态为可 JSON 存储的 dict。"""
    if isinstance(data, dict):
        clean = {}
        for k, v in data.items():
            if k.startswith("__"):
                continue
            try:
                json.dumps(v, ensure_ascii=False)
                clean[k] = v
            except (TypeError, ValueError):
                clean[k] = str(v)
        return clean
    return {}
