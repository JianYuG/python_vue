"""创建 file_storage 表"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings
from app.models.sys_user import Base
import app.models.file_storage  # noqa: 确保模型注册到 Base.metadata


async def run():
    engine = create_async_engine(settings.ASYNC_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
    print("table created ok")


if __name__ == "__main__":
    asyncio.run(run())
