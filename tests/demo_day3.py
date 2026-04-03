from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Annotated, Literal



#1. 定义State
class AgentState(TypedDict):
    user_input: str
    current_node: str
    needs_clarification: bool
    clarified: bool  # 新增：标记是否已澄清

# 2.定义节点
def planner_node(state: AgentState):
    print(f"planner 处理: {state['user_input']}")
    # 如果已经澄清过，不再重复判断
    if state.get("clarified", False):
        print("  -> 已澄清，直接进入 solution")
        return{
            "current_node": "planner",
            "needs_clarification": False
        }
    # 模拟:如果输入包含"?",需要澄清"
    needs = "?" in state["user_input"]
    return{
        "current_node": "planner",
        "needs_clarification": needs
    }

def solution_node(state: AgentState):
    print("Solution 生成方案...")
    return{"current_node": "solution"}

def clarification_node(state: AgentState):
    print("等待用户澄清...")
    # 关键：澄清后需要将 needs_clarification 设为 False，同时标记 clarified=True
    return{
        "current_node": "clarification",
        "needs_clarification": False,  # 澄清完成，不再需要澄清
        "clarified": True  # 标记已澄清，防止 planner 再次判断
    }


# 3,定义路由
def route_after_planner(state: AgentState) -> Literal["clarification", "solution"]:
    if state.get("needs_clarification"):
        return "clarification"
    else:
        return "solution"

# 4. 构建图
builder = StateGraph(AgentState)
builder.add_node("planner", planner_node)
builder.add_node("solution", solution_node)
builder.add_node("clarification", clarification_node)

builder.add_edge(START, "planner")

builder.add_conditional_edges("planner", route_after_planner)
builder.add_edge("clarification", "planner")  # 澄清后回到planner
builder.add_edge("solution", END)

graph = builder.compile()

# 5.测试两种场景
print("=== 场景1：需要澄清 ===")
result1 = graph.invoke({"user_input": "我要一个网站?"})
print(f"结果: {result1}\n")

print("=== 场景2：不需要澄清 ===")
result2 = graph.invoke({"user_input": "我要一个网站"})
print(f"结果: {result2}\n")
