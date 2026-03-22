"""Streamlit 前端界面。

展示工作流状态、中间产物和人工审批区域。
通过 HTTP 请求与 FastAPI 后端交互。
"""

from __future__ import annotations

import json
import time

import httpx
import streamlit as st

# ── 配置 ──────────────────────────────────────────────────
API_BASE = "http://127.0.0.1:8000"

st.set_page_config(page_title="多智能体需求交付系统", page_icon="🤖", layout="wide")
st.title("多智能体需求交付系统 V1")
st.caption("基于 LangChain + LangGraph 的状态驱动多 Agent 协作系统")

# ── 侧边栏：工作流说明 ──────────────────────────────────────
with st.sidebar:
    st.header("工作流节点")
    st.markdown("""
    ```
    START
      ↓
    Input Normalize
      ↓
    Planner → [需要澄清?] → 人工澄清
      ↓
    Solution
      ↓
    Engineer
      ↓
    Reviewer → [未通过?] → 回流
      ↓
    Human Approval
      ↓
    Package Output
      ↓
    END
    ```
    """)
    st.divider()
    st.markdown("**最大回流次数**: 2")
    st.markdown("**API 地址**: " + API_BASE)

# ── Session State 初始化 ──────────────────────────────────
if "task_id" not in st.session_state:
    st.session_state.task_id = None
if "task_status" not in st.session_state:
    st.session_state.task_status = None

# ── Tab 布局 ──────────────────────────────────────────────
tab_create, tab_status, tab_history = st.tabs(["创建任务", "任务详情", "历史任务"])

# ── Tab 1: 创建任务 ──────────────────────────────────────
with tab_create:
    st.subheader("输入业务需求")
    user_input = st.text_area(
        "请描述你的业务需求：",
        height=150,
        placeholder="例如：我想开发一个在线教育平台，支持视频课程、直播教学、作业提交和成绩管理...",
    )

    if st.button("提交需求", type="primary", disabled=not user_input.strip()):
        with st.spinner("正在创建任务并启动工作流..."):
            try:
                resp = httpx.post(
                    f"{API_BASE}/tasks",
                    json={"user_input": user_input.strip()},
                    timeout=120.0,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    st.session_state.task_id = data["task_id"]
                    st.session_state.task_status = data["status"]
                    st.success(f"任务已创建: {data['task_id']} — {data['message']}")
                else:
                    st.error(f"创建失败: {resp.text}")
            except httpx.ConnectError:
                st.error("无法连接后端服务，请确保 FastAPI 已启动 (uvicorn app.main:app)")
            except Exception as e:
                st.error(f"请求异常: {e}")

# ── Tab 2: 任务详情与交互 ──────────────────────────────────
with tab_status:
    col_input, col_detail = st.columns([1, 2])

    with col_input:
        task_id_input = st.text_input(
            "任务 ID",
            value=st.session_state.task_id or "",
        )
        if st.button("查询状态"):
            st.session_state.task_id = task_id_input

    task_id = st.session_state.task_id

    if task_id:
        with col_detail:
            try:
                resp = httpx.get(f"{API_BASE}/tasks/{task_id}", timeout=10.0)
                if resp.status_code == 200:
                    status_data = resp.json()
                    st.session_state.task_status = status_data["status"]

                    col_s1, col_s2, col_s3 = st.columns(3)
                    col_s1.metric("状态", status_data["status"])
                    col_s2.metric("当前节点", status_data["current_node"] or "-")
                    col_s3.metric("回流次数", status_data["reflow_count"])

                    if status_data.get("interrupt_info"):
                        st.info(f"中断信息: {json.dumps(status_data['interrupt_info'], ensure_ascii=False, indent=2)}")
                else:
                    st.warning(f"查询失败: {resp.text}")
            except httpx.ConnectError:
                st.error("无法连接后端服务")
            except Exception as e:
                st.error(f"查询异常: {e}")

        # 人工交互区域
        if st.session_state.task_status == "waiting_human":
            st.divider()
            st.subheader("人工操作")

            feedback_text = st.text_area("反馈内容（澄清信息或修改意见）：", key="feedback_input")

            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                if st.button("提交反馈", type="secondary"):
                    with st.spinner("提交中..."):
                        try:
                            resp = httpx.post(
                                f"{API_BASE}/tasks/{task_id}/feedback",
                                json={"feedback": feedback_text},
                                timeout=120.0,
                            )
                            if resp.status_code == 200:
                                data = resp.json()
                                st.session_state.task_status = data["status"]
                                st.success(data["message"])
                                st.rerun()
                            else:
                                st.error(f"提交失败: {resp.text}")
                        except Exception as e:
                            st.error(f"提交异常: {e}")

            with col_btn2:
                if st.button("批准通过", type="primary"):
                    with st.spinner("审批中..."):
                        try:
                            resp = httpx.post(
                                f"{API_BASE}/tasks/{task_id}/feedback",
                                json={"feedback": feedback_text, "approved": True},
                                timeout=120.0,
                            )
                            if resp.status_code == 200:
                                data = resp.json()
                                st.session_state.task_status = data["status"]
                                st.success(data["message"])
                                st.rerun()
                            else:
                                st.error(f"审批失败: {resp.text}")
                        except Exception as e:
                            st.error(f"审批异常: {e}")

        # 查看交付结果
        if st.session_state.task_status == "completed":
            st.divider()
            st.subheader("交付结果")
            try:
                resp = httpx.get(f"{API_BASE}/tasks/{task_id}/result", timeout=30.0)
                if resp.status_code == 200:
                    result = resp.json()
                    deliverable = result.get("deliverable", {})

                    # 需求澄清
                    with st.expander("需求澄清结果", expanded=False):
                        st.json(deliverable.get("clarified_requirement", {}))

                    # PRD
                    with st.expander("PRD 产品方案", expanded=True):
                        st.json(deliverable.get("prd_doc", {}))

                    # 技术设计
                    with st.expander("技术设计方案", expanded=False):
                        st.json(deliverable.get("technical_design", {}))

                    # 代码骨架
                    with st.expander("代码骨架建议", expanded=False):
                        st.json(deliverable.get("code_scaffold", {}))

                    # 评审结果
                    with st.expander("评审报告", expanded=False):
                        st.json(deliverable.get("review_result", {}))

                    # 导出文件
                    exported = result.get("exported_files", {})
                    if exported:
                        st.subheader("导出文件")
                        for name, path in exported.items():
                            st.text(f"{name}: {path}")
                else:
                    st.warning(resp.text)
            except Exception as e:
                st.error(f"获取结果异常: {e}")

# ── Tab 3: 历史任务 ──────────────────────────────────────
with tab_history:
    st.subheader("历史任务列表")
    if st.button("刷新列表"):
        pass  # 触发重新渲染

    try:
        resp = httpx.get(f"{API_BASE}/tasks", timeout=10.0)
        if resp.status_code == 404:
            st.info("暂无历史任务（列表接口暂未实现）")
        elif resp.status_code == 200:
            tasks = resp.json()
            if tasks:
                for t in tasks:
                    with st.container():
                        cols = st.columns([2, 3, 1, 1])
                        cols[0].text(t.get("task_id", ""))
                        cols[1].text(t.get("user_input", "")[:60])
                        cols[2].text(t.get("status", ""))
                        if cols[3].button("查看", key=f"view_{t.get('task_id')}"):
                            st.session_state.task_id = t["task_id"]
                            st.rerun()
            else:
                st.info("暂无历史任务")
    except httpx.ConnectError:
        st.warning("后端服务未启动，无法获取历史任务")
    except Exception:
        st.info("暂无历史任务")
