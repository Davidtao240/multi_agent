from langgraph.graph import StateGraph, START, END
from typing import TypedDict

class State(TypedDict):
    message: str

def node_a(state: State):
    return{"message": state["message"] + "->A"}

def node_b(state: State):
    return{"message": state["message"] + "->B"}

#构建图
builder = StateGraph(State)
builder.add_node("A", node_a)
builder.add_node("B", node_b)
builder.add_edge(START, "A")
builder.add_edge("A", "B")
builder.add_edge("B", END)

graph = builder.compile()

#运行
result = graph.invoke({"message": "Start"})
print(result)  # 输出: {'message': 'Start->A->B'}