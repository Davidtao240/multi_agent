from fastapi import FastAPI,Path,Query,HTTPException,Depends
from pydantic import BaseModel, Field
from typing import List, Optional


app = FastAPI()

#-------pydantic 模型
class UserCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    email: str = Field(..., pattern=r"^[\w\.-]+@[\w\.-]+\.\w+$")
    age: Optional[int] = Field(None, ge=0, le=150)

class UseroutPut(BaseModel):
    id: int 
    name: str
    email: str
   
    class config:
        from_attributes = True 


#-------------路由----------------

#1. GET -查询参数
@app.get("/users",response_model=List[UseroutPut])
async def list_users(
    skip: int = Query(0, description="跳过数量"),
    limit: int = Query(10, description="限制数量")
):
    """获取用户列表(分页)"""
    return[{"id": 1, "name": "Zhang San", "email": "zhangsan@example.com"}]

# 2. GET - 路径参数
@app.get(f"/users/{user_id}", response_model=UseroutPut)
async def get_user(
    user_id: int = Path(..., description="用户ID")
):
    """获取单个用户"""
    if user_id != 1:
        raise HTTPException(status_code=404, detail="用户不存在")
    return {"id": 1, "name": "Zhang San", "email": "zhangsan@example.com"}

# 3. POST - 请求体
@app.post("/users", response_model=UseroutPut, status_code=201)
async def create_user(user: UserCreate):
    """创建用户"""
    #实际会保存到数据库
    return {"id": 1, "name": user.name, "email": user.email}

# 4. PUT - 更新
@app.put(f"/users/{user_id}", response_model=UseroutPut)
async def update_user(user_id: int, user : UserCreate):
    """更新用户"""
    return { "id": user_id, "name": user.name, "email": user.email }

# 5. DELETE - 删除
@app.delete(f"/users/{user_id}", response_model=UseroutPut)
async def delete_user(user_id: int):
    """删除用户"""
    return {"message": f"用户 {user_id} 删除成功"}
