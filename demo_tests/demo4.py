#实现项目的完整路由逻辑

from typing import Literal

def route_after_planner(state) -> Literal["human_clarification", "solution"]:
    """实现项目中的router_after_planner"""
    if state.get("needs_human_clarification", False):
        return "human_clarification"
    else:
        return "solution"

def router_after_review(state) -> Literal["human_clarification", "solution","engineer"]:
    """实现项目中的router_after_review"""
    review = state.get("review_result",{})

    #通过 -> human_approval
    if review.get("passed", False):
        return "human_approval"

    #回流次数超限 -> human_approval
    reflow_count = state.get("reflow_count", 0)
    max_reflow = state.get("max_reflow_count", 2)
    if reflow_count >= max_reflow:
        return "human_approval"

    # 根据reflow_target 决定回流到哪里
    reflow_target = review.get("reflow_target", "none")
    if reflow_target == "solution":
        return "solution"
    elif reflow_target == "engineer":
        return "engineer"
    else:
        return "human_approval"
    
def route_after_human_approval(state) -> Literal["package_output", "solution"]:
        """实现项目中的route_after_human_approval"""
        if state.get("human_approved", False):
            return "package_output"
        return "solution"        





#测试
test_state = {
    "review_result":{"passed": False, "reflow_target":"solution"},
    "reflow_count":1,
    "max_reflow_count":2
}

print(router_after_review(test_state))
