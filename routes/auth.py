"""认证路由 - JWT Token 登录 + 用户管理"""
from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
import jwt
import time
import database
import config

router = APIRouter(prefix="/api/auth", tags=["auth"])
security = HTTPBearer(auto_error=False)


def create_token(user_id: int, username: str) -> str:
    """生成 JWT Token"""
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": int(time.time()) + 24 * 3600,
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm="HS256")


def get_current_user(request: Request):
    """获取当前用户 - 直接从 request header 解析 token，不依赖 HTTPBearer"""
    auth_header = request.headers.get("authorization", "")
    if not auth_header:
        raise HTTPException(status_code=401, detail="未提供认证令牌")
    
    # 支持 "Bearer xxx" 格式
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="认证令牌格式错误")
    
    token = parts[1]
    if not token:
        raise HTTPException(status_code=401, detail="认证令牌为空")

    try:
        payload = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="令牌已过期")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="无效的认证令牌")

    try:
        user_id = int(payload.get("sub", 0))
        conn = database.get_conn()
        user = conn.execute(
            "SELECT id, username, display_name, role, channel, info_source, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=401, detail="用户不存在")
        return dict(user)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str
    password: str
    display_name: str = ""
    role: str = "英文官网"
    channel: str = "英文官网"
    info_source: str = ""


class UpdateUserRequest(BaseModel):
    display_name: Optional[str] = None
    role: Optional[str] = None
    channel: Optional[str] = None
    info_source: Optional[str] = None
    password: Optional[str] = None


@router.post("/login")
async def login(req: LoginRequest):
    """用户登录"""
    user = database.get_user_by_username(req.username)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    if not database.verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_token(user["id"], user["username"])

    return {
        "token": token,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "display_name": user["display_name"],
            "role": user["role"],
            "channel": user.get("channel", ""),
            "info_source": user.get("info_source", ""),
            "created_at": user["created_at"],
        },
    }


@router.get("/me")
async def get_me(user: dict = Depends(get_current_user)):
    """获取当前用户信息"""
    return {
        "id": user["id"],
        "username": user["username"],
        "display_name": user["display_name"],
        "role": user["role"],
        "channel": user.get("channel", ""),
        "info_source": user.get("info_source", ""),
        "created_at": user["created_at"],
    }


@router.get("/users")
async def list_users(user: dict = Depends(get_current_user)):
    """获取所有用户列表（仅管理员）"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    users = database.get_all_users()
    return [{"id": u["id"], "username": u["username"], "display_name": u["display_name"],
             "role": u["role"], "channel": u.get("channel", ""), "info_source": u.get("info_source", ""), "created_at": u["created_at"]}
            for u in users]


@router.post("/users")
async def create_user(req: CreateUserRequest, user: dict = Depends(get_current_user)):
    """创建新用户（仅管理员）"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")

    if not req.username.strip():
        raise HTTPException(status_code=400, detail="用户名不能为空")
    if not req.password.strip():
        raise HTTPException(status_code=400, detail="密码不能为空")

    existing = database.get_user_by_username(req.username.strip())
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在")

    try:
        import bcrypt
        password_hash = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
    except ImportError:
        import hashlib
        password_hash = hashlib.sha256(req.password.encode()).hexdigest()

    user_id = database.create_user(
        username=req.username.strip(),
        password_hash=password_hash,
        display_name=req.display_name.strip() or req.username.strip(),
        role=req.role,
        channel=req.channel,
        info_source=req.info_source,
    )
    return {"id": user_id, "message": "用户创建成功"}


@router.put("/users/{user_id}")
async def update_user(user_id: int, req: UpdateUserRequest, user: dict = Depends(get_current_user)):
    """更新用户信息（仅管理员）"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")

    password_hash = None
    if req.password:
        try:
            import bcrypt
            password_hash = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
        except ImportError:
            import hashlib
            password_hash = hashlib.sha256(req.password.encode()).hexdigest()

    database.update_user(
        user_id=user_id,
        display_name=req.display_name,
        role=req.role,
        channel=req.channel,
        info_source=req.info_source,
        password_hash=password_hash,
    )
    return {"message": "更新成功"}


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, user: dict = Depends(get_current_user)):
    """删除用户（仅管理员，不能删除自己）"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    if user["id"] == user_id:
        raise HTTPException(status_code=400, detail="不能删除自己")

    database.delete_user(user_id)
    return {"message": "用户已删除"}
