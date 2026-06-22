"""
数据库连接与配置 —— 异步驱动
本地开发默认使用 SQLite，生产环境通过环境变量 DATABASE_URL 切换到 PostgreSQL
"""
import os
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 生产环境设置: export DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/chinese_exam
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite+aiosqlite:///./chinese_exam.db",
)

_connect_args = {}
_pool_config = {}
if DATABASE_URL.startswith("sqlite"):
    # SQLite 并发优化：WAL 模式 + busy timeout + 连接池
    _connect_args = {
        "check_same_thread": False,
        "timeout": 30,  # busy timeout 30s
    }
    _pool_config = {
        "pool_size": 5,
        "max_overflow": 5,
        "pool_recycle": 300,
        "pool_pre_ping": True,
    }
else:
    _connect_args = {}
    _pool_config = {"pool_size": 20, "max_overflow": 10, "pool_pre_ping": True}

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    connect_args=_connect_args,
    **_pool_config,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncSession:
    """FastAPI 依赖注入：获取数据库会话"""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """创建所有表并启用 WAL 模式（开发/测试用）"""
    from app.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # SQLite WAL 模式：允许并发读写
        if DATABASE_URL.startswith("sqlite"):
            await conn.execute(text("PRAGMA journal_mode=WAL"))


async def drop_db():
    """删除所有表"""
    from app.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
