from typing import TypedDict, Annotated

from numpy import log

def _replace(existing, new):
    return new

def _append_list(existing:list, new:list):
    return existing + new

class TestState(TypedDict):
    #替换策略
    counter: Annotated[int, _replace]
    #追加策略
    logs: Annotated[list, _append_list]

#模拟节点执行  
def node_1(state: TestState):
    return {
        "counter": 1,
        "logs": [{"node": "node_2", "msg": "执行了"}]
    }

def node_2(state: TestState):
    return {
        "counter": 2,   #会覆盖node_1的counter
        "logs": [{"node": "node_2", "msg": "执行了"}]  #会追加node_1的logs
    }

#观察结果: counter为2, logs为node_1和node_2的logs的组合

if __name__ == "__main__":
    state : TestState = {
        "counter": 0,
        "logs": []
    }

    print("初始状态", state)

    #执行 node_1
    result1 = node_1(state)
    print("执行 node_1", result1)

    #更新状态
    state["counter"] = result1["counter"]
    state["logs"] = _append_list(state["logs"], result1["logs"])
    print("更新状态", state)

    #执行 node_2
    result2 = node_2(state)
    print("执行 node_2", result2)

    #更新状态
    state["counter"] = result2["counter"]
    state["logs"] = _append_list(state["logs"], result2["logs"])
    print("更新状态", state)


