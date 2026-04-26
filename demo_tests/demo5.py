from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import MemorySaver
from typing import TypedDict

class State(TypedDict):
    input : str
    human_feedback: str
    approved: bool

def process_node(state: State) -> State:
    print(f"处理输入: {state['input']}")
    #模拟需要人工确认的场景
    response = interrupt({
        "type": "confirmation",
        "message": "是否确认处理该输入？",
        "data": state["input"].upper()
    })

    #当使用Command(resume=...)后，response 会接收到resume的值
    return {"human_feedback": response}

def final_node(state: State) -> State:
    print(f"最终处理结果,人工反馈: {state.get('human_feedback','无')}")
    return {"approved": True}

builder = StateGraph(State)
builder.add_node("process", process_node)
builder.add_node("final", final_node)
builder.add_edge(START, "process")
builder.add_edge("process", "final")
builder.add_edge("final", END)

# 必须设置 checkpointer 才能使用 get_state() 和持久化
checkpointer = MemorySaver()
graph = builder.compile(checkpointer=checkpointer)

#第一次调用 - 会中断
config = {"configurable": {"thread_id": "demo_1"}}
try:
    result = graph.invoke({"input": "hello world"}, config)
    print(f"直接结果: {result}")
except Exception as e:
    print(f"中断结果: {e}")

#查看状态
state = graph.get_state(config)
print(f"当前状态: {state}")

#恢复执行 - 模拟人工反馈
print("恢复执行 - 模拟人工反馈")
result = graph.invoke(Command(resume="用户确认通过"), config)
print(f"最终结果: {result}")
