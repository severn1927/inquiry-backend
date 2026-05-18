"""
询盘邮件管理系统 - Web版后端入口
FastAPI + SQLite + JWT认证
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import database
import time as _time

# 路由模块
from routes.auth import router as auth_router
from routes.analyze import router as analyze_router
from routes.inquiries import router as inquiries_router
from routes.settings import router as settings_router
from routes.schedule import router as schedule_router
from routes.export import router as export_router
from routes.dashboard import router as dashboard_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化数据库"""
    database.init_db()
    yield


app = FastAPI(
    title="询盘邮件管理系统",
    description="AI驱动的客户询盘分析与管理平台",
    version="3.0.0",
    lifespan=lifespan,
    redirect_slashes=False,  # 禁用自动尾部斜杠重定向，避免 proxy 丢失 Authorization header
)

# CORS 配置（同时允许3000和5173端口）
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://www.2i8i.com",
        "http://www.2i8i.com",
        "https://2i8i.com",
        "http://2i8i.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 请求日志中间件
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = _time.time()
    response = await call_next(request)
    duration = _time.time() - start
    auth = request.headers.get("authorization", "NO_TOKEN")
    token_preview = auth[:50] if auth != "NO_TOKEN" else "NO_TOKEN"
    if request.url.path.startswith("/api/"):
        print(f"[API] {request.method} {request.url.path} -> {response.status_code} ({duration:.2f}s) token={token_preview}")
    return response

# 注册路由
app.include_router(auth_router)
app.include_router(analyze_router)
app.include_router(inquiries_router)
app.include_router(settings_router)
app.include_router(schedule_router)
app.include_router(export_router)
app.include_router(dashboard_router)


@app.get("/api/health")
async def health_check():
    """健康检查接口"""
    return {"status": "ok", "version": "3.0.0"}
