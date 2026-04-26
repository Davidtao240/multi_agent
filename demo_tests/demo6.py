#demo6 - 结构化输出实践

from pydantic import BaseModel, Field
from typing import List, Literal



#1.定义schema （模拟项目中的结构)
class FeatureModule(BaseModel):
    name: str = Field(description="功能模块名称")
    description: str = Field(description="功能描述")
    priority: Literal["high", "medium", "low"] = Field(description="功能优先级")

class PRDDocument(BaseModel):
    title: str = Field(description="产品标题")
    description: str = Field(description="产品描述")
    features_modules: List[FeatureModule] = Field(default_factory=list, description="功能模块列表")

    class Config:
        json_schema_extra = {
            "example": {
                "title": "产品标题",
                "description": "这是一个示例产品",
                "features_modules": [
                    {
                        "name": "功能模块名称",
                        "description": "功能模块描述",
                        "priority": "high"
                    }
                ]
            }
        }

# 2.测试Schema
prd = PRDDocument(
    title = "测试产品",
    description = "测试描述",
    features_modules = [
        FeatureModule(
            name = "功能A",
            description = "功能模块描述A",
            priority = "high"
        )
    ]
)
print(prd.model_dump_json(indent=2))

# 3.结合LLM使用
