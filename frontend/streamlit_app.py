"""Streamlit 前端界面。

展示工作流状态、中间产物和人工审批区域。
通过 HTTP 请求与 FastAPI 后端交互。
"""

from __future__ import annotations

import json
import os
import time

import httpx
import streamlit as st

# ── 配置 ──────────────────────────────────────────────────
API_BASE = os.getenv("API_BASE", "http://127.0.0.1:8000")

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
# 如果有任务ID，默认切换到任务详情标签页
default_tab = 1 if st.session_state.get("task_id") else 0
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
                    st.success(f"✅ 任务已创建: {data['task_id']}")
                    st.info(f"📋 任务状态: {data['message']}")
                    st.warning("👉 请点击上方【任务详情】标签页查看任务进度")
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
                resp = httpx.get(f"{API_BASE}/tasks/{task_id}", timeout=60.0)
                if resp.status_code == 200:
                    status_data = resp.json()
                    st.session_state.task_status = status_data["status"]
                    st.session_state.status_data = status_data

                    col_s1, col_s2, col_s3 = st.columns(3)
                    col_s1.metric("状态", status_data["status"])
                    col_s2.metric("当前节点", status_data["current_node"] or "-")
                    col_s3.metric("回流次数", status_data["reflow_count"])

                    # 显示执行进度
                    node_order = ["input_normalize", "planner", "human_clarification", "solution", "engineer", "reviewer", "human_approval", "package_output"]
                    current_node = status_data.get("current_node", "")
                    if current_node in node_order:
                        progress = (node_order.index(current_node) + 1) / len(node_order)
                        st.progress(progress, text=f"执行进度: {current_node}")
                    elif status_data.get("status") == "completed":
                        st.progress(1.0, text="执行完成")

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

            # 显示 Reviewer Agent 的评审结果（如果在 reviewer 节点）
            status_data = st.session_state.get("status_data", {})
            if status_data.get("review_result"):
                review = status_data["review_result"]
                with st.expander("查看评审结果", expanded=True):
                    col_r1, col_r2, col_r3 = st.columns(3)
                    col_r1.metric("总体评分", review.get("overall_score", 0))
                    col_r2.metric("PRD评分", review.get("prd_score", 0))
                    col_r3.metric("技术设计评分", review.get("tech_score", 0))
                    
                    if review.get("passed"):
                        st.success(f"评审结论: 通过 - {review.get('summary', '')}")
                    else:
                        st.error(f"评审结论: 未通过 - {review.get('summary', '')}")
                    
                    issues = review.get("issues", [])
                    if issues:
                        st.warning("发现问题:")
                        for issue in issues:
                            st.write(f"- [{issue.get('severity', 'medium')}] {issue.get('description', '')}")
                    
                    suggestions = review.get("suggestions", [])
                    if suggestions:
                        st.info("改进建议:")
                        for s in suggestions:
                            st.write(f"- {s}")

            # 显示 PRD 文档（如果在 reviewer 或更后阶段）
            if status_data.get("prd_doc"):
                with st.expander("查看 PRD 产品方案", expanded=False):
                    prd = status_data["prd_doc"]
                    md_content = f"""# {prd.get('product_name', '产品方案')}

## 产品定位
{prd.get('positioning', '')}

## 用户故事
"""
                    for story in prd.get('user_stories', []):
                        md_content += f"- **作为** {story.get('role', '')}，**我希望** {story.get('action', '')}，**从而** {story.get('benefit', '')}\n"
                    
                    md_content += "\n## 功能模块\n"
                    for module in prd.get('feature_modules', []):
                        md_content += f"\n### {module.get('name', '')} ({module.get('priority', 'P1')})\n"
                        md_content += f"{module.get('description', '')}\n"
                        if module.get('sub_features'):
                            md_content += "**子功能：**\n"
                            for sf in module['sub_features']:
                                md_content += f"- {sf}\n"
                    
                    if prd.get('user_flows'):
                        md_content += "\n## 用户流程\n"
                        for flow in prd['user_flows']:
                            md_content += f"\n### {flow.get('name', '')}\n"
                            for i, step in enumerate(flow.get('steps', []), 1):
                                md_content += f"{i}. {step}\n"
                    
                    if prd.get('non_functional_requirements'):
                        md_content += "\n## 非功能性需求\n"
                        for nfr in prd['non_functional_requirements']:
                            md_content += f"- **{nfr.get('category', '')}**: {nfr.get('description', '')}"
                            if nfr.get('metric'):
                                md_content += f" ({nfr['metric']})"
                            md_content += "\n"
                    
                    if prd.get('success_metrics'):
                        md_content += "\n## 成功指标\n"
                        for metric in prd['success_metrics']:
                            md_content += f"- {metric}\n"
                    
                    if prd.get('out_of_scope'):
                        md_content += "\n## 不在范围内\n"
                        for item in prd['out_of_scope']:
                            md_content += f"- {item}\n"
                    
                    st.markdown(md_content)

            # 显示技术设计（如果在 reviewer 或更后阶段）
            if status_data.get("technical_design"):
                with st.expander("查看技术设计方案", expanded=False):
                    design = status_data["technical_design"]
                    md_content = f"""# 技术设计方案

## 架构概述
{design.get('architecture_overview', '')}

## 架构风格
{design.get('architecture_style', '')}

## 服务组件
"""
                    for svc in design.get('services', []):
                        md_content += f"\n### {svc.get('name', '')}\n"
                        md_content += f"{svc.get('responsibility', '')}\n"
                        if svc.get('tech_stack'):
                            md_content += f"**技术栈**: {', '.join(svc['tech_stack'])}\n"
                    
                    db = design.get('db_schema', {})
                    if db:
                        md_content += "\n## 数据库设计\n"
                        md_content += f"**数据库类型**: {db.get('database_type', 'PostgreSQL')}\n\n"
                        for table in db.get('tables', []):
                            md_content += f"### {table.get('table_name', '')}\n"
                            md_content += f"{table.get('description', '')}\n\n"
                            if table.get('columns'):
                                md_content += "| 列名 | 类型 | 可空 | 描述 |\n"
                                md_content += "|------|------|------|------|\n"
                                for col in table['columns']:
                                    md_content += f"| {col.get('name', '')} | {col.get('type', '')} | {col.get('nullable', 'YES')} | {col.get('description', '')} |\n"
                            if table.get('indexes'):
                                md_content += f"\n**索引**: {', '.join(table['indexes'])}\n"
                        if db.get('relationships'):
                            md_content += "\n**表间关系**: " + ', '.join(db['relationships']) + "\n"
                    
                    if design.get('api_endpoints'):
                        md_content += "\n## API 设计\n"
                        for api in design['api_endpoints']:
                            auth = "🔒" if api.get('auth_required', True) else "🔓"
                            md_content += f"\n### {auth} `{api.get('method', 'GET')}` {api.get('path', '')}\n"
                            md_content += f"{api.get('description', '')}\n"
                            if api.get('request_body'):
                                md_content += f"\n**请求**: {api['request_body']}\n"
                            if api.get('response_body'):
                                md_content += f"**响应**: {api['response_body']}\n"
                    
                    if design.get('tech_risks'):
                        md_content += "\n## 技术风险\n"
                        for risk in design['tech_risks']:
                            md_content += f"\n### {risk.get('risk', '')} ({risk.get('impact', 'medium')})\n"
                            if risk.get('mitigation'):
                                md_content += f"**缓解措施**: {risk['mitigation']}\n"
                    
                    st.markdown(md_content)

            # 显示待澄清问题（如果有）
            if status_data.get("clarified_requirement"):
                clarified = status_data["clarified_requirement"]
                open_questions = clarified.get("open_questions", [])
                if open_questions:
                    st.warning("**待澄清问题：**")
                    for i, q in enumerate(open_questions, 1):
                        st.write(f"{i}. {q}")
                # 显示需求摘要
                summary = clarified.get("summary", "")
                if summary:
                    st.info(f"**需求摘要：** {summary}")

            feedback_text = st.text_area("反馈内容（澄清信息或修改意见）：", key="feedback_input")

            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                if st.button("提交反馈", type="secondary"):
                    with st.spinner("提交中..."):
                        try:
                            resp = httpx.post(
                                f"{API_BASE}/tasks/{task_id}/feedback",
                                json={"feedback": feedback_text},
                                timeout=300.0,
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
                                timeout=300.0,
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
