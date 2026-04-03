"""Demo: 支持多次澄清 + 最大次数限制"""
from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Annotated, Literal


def _replace(existing, new):
    return new


class AgentState(TypedDict):
    user_input: str
    current_node: str
    needs_clarification: bool
    human_feedback: str
    clarification_count: int  # 澄清次数计数
    max_clarifications: int   # 最大澄清次数


def planner_node(state: AgentState):
    """Planner：判断是否需要澄清，支持多次澄清"""
    print(f"\n[Planner] 处理输入: {state['user_input']}")
    
    # 获取历史反馈（如果有）
    feedback = state.get("human_feedback", "")
    if feedback:
        print(f"[Planner] 收到用户反馈: {feedback}")
    
    # 检查是否超过最大澄清次数
    count = state.get("clarification_count", 0)
    max_count = state.get("max_clarifications", 3)
    
    if count >= max_count:
        print(f"[Planner] 已澄清 {count} 次，达到上限 {max_count}，强制通过")
        return {
            "current_node": "planner",
            "needs_clarification": False
        }
    
    # 模拟 LLM 判断：如果输入短或反馈不够详细，继续澄清
    # 实际项目中这里调用 LLM 判断
    combined_input = state['user_input'] + feedback
    needs_more = len(combined_input) < 20  # 简单规则：总长度<20需要澄清
    
    if needs_more:
        print(f"[Planner] 信息不足，需要第 {count + 1} 次澄清")
    else:
        print(f"[Planner] 信息充足，无需澄清")
    
    return {
        "current_node": "planner",
        "needs_clarification": needs_more
    }


def clarification_node(state: AgentState):
    """人工澄清：收集用户反馈，增加计数"""
    count = state.get("clarification_count", 0)
    
    # 模拟 interrupt：等待用户输入
    print(f"\n[Clarification] 第 {count + 1} 次澄清")
    print("[Clarification] 请输入补充信息（模拟）: ", end="")
    
    # 模拟用户输入（实际项目中用 interrupt）
    # 这里用简单逻辑模拟：每次加一些内容
    simulated_inputs = [
        "我要一个电商网站",
        "需要用户登录和商品展示",
        "还有购物车和支付功能"
    ]
    
    if count < len(simulated_inputs):
        user_input = simulated_inputs[count]
        print(user_input)
    else:
        user_input = "足够了"
        print(user_input)
    
    return {
        "current_node": "clarification",
        "human_feedback": user_input,
        "clarification_count": count + 1,  # 关键：增加计数
        "needs_clarification": False  # 临时设为 False，让 planner 重新判断
    }


def solution_node(state: AgentState):
    """Solution：生成方案"""
    print(f"\n[Solution] 生成方案...")
    print(f"[Solution] 基于输入: {state['user_input']}")
    if state.get("human_feedback"):
        print(f"[Solution] 用户补充: {state['human_feedback']}")
    return {"current_node": "solution"}


def route_after_planner(state: AgentState) -> Literal["clarification", "solution"]:
    if state.get("needs_clarification"):
        return "clarification"
    return "solution"


# 构建图
builder = StateGraph(AgentState)
builder.add_node("planner", planner_node)
builder.add_node("clarification", clarification_node)
builder.add_node("solution", solution_node)

builder.add_edge(START, "planner")
builder.add_conditional_edges("planner", route_after_planner)
builder.add_edge("clarification", "planner")  # 澄清后回到 planner
builder.add_edge("solution", END)

graph = builder.compile()

# 测试：短输入，需要多次澄清
print("=" * 50)
print("测试：短输入 '我要网站'，需要多次澄清")
print("=" * 50)

result = graph.invoke({
    "user_input": "我要网站",
    "max_clarifications": 3
})

print("\n" + "=" * 50)
print(f"最终状态: {result}")
print("=" * 50)
