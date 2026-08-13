from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

# 异步引擎
engine = create_async_engine(
    settings.ASYNC_DATABASE_URL,
    echo=settings.DEBUG,
    pool_size=10,
    max_overflow=20,
    pool_recycle=3600,
    pool_pre_ping=True,
)

# 异步会话工厂
AsyncSessionLocal = sessionmaker(
    bind=engine,               # 绑定引擎
    class_=AsyncSession,       # 指定会话类为 AsyncSession
    expire_on_commit=False,   # 配置会话在提交后不自动过期
)


async def get_db():
    """依赖注入：获取异步数据库会话"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
