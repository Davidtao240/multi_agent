"""FastAPI 应用入口。"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes_task import router as task_router
from app.storage.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理：启动时初始化数据库。"""
    await init_db()
    yield

# 创建FastAPI应用实例
app = FastAPI(
    title="多智能体需求交付系统",
    description="基于 LangChain + LangGraph 的多 Agent 协作系统，将自然语言需求转化为项目交付包。",
    version="1.0.0",
    lifespan=lifespan,
)

# 注册路由
app.include_router(task_router)

#健康检查
@app.get("/health")
async def health():
    return {"status": "ok"}
