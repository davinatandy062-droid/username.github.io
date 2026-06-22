"""
FastAPI 应用入口 —— 人教版语文答题与考试系统
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.database import init_db, async_session_factory
from app.routers import exam, grading, knowledge


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：创建表结构并自动初始化种子数据"""
    await init_db()
    # 自动初始化种子数据（若表为空）
    from app.models import Grade
    async with async_session_factory() as session:
        result = await session.execute(select(Grade).limit(1))
        if result.scalar_one_or_none() is None:
            from app.data.seed import seed_all
            await seed_all(session)
    yield


app = FastAPI(
    title="人教版语文答题与考试系统",
    description=(
        "基于人教版一至六年级语文核心知识点与题型体系，"
        "提供自动组卷、答题判分、知识点溯源等功能。"
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# 跨域支持（前端独立部署时使用）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(exam.router)
app.include_router(grading.router)
app.include_router(knowledge.router)

# 静态文件服务（青绿山水前端）
_static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
if os.path.isdir(_static_dir):
    app.mount("/app", StaticFiles(directory=_static_dir, html=True), name="static")


@app.get("/", tags=["系统"])
async def root():
    return {
        "system": "人教版语文答题与考试系统",
        "version": "1.0.0",
        "docs": "/docs",
        "ui": "/app",
    }


@app.get("/api/health", tags=["系统"])
async def health_check():
    return {"status": "ok"}


# ---------- 开发调试入口 ----------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8001, reload=True)
