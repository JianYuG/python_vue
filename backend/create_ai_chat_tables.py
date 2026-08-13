"""创建 AI 对话相关表（ai_chat_session / ai_chat_message）

用法（务必使用虚拟环境的 python）：
    cd backend
    .\venv\Scripts\python.exe create_ai_chat_tables.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.models.sys_user import Base
import app.models.ai_chat  # noqa: F401  确保模型注册到 Base.metadata


async def run():
    engine = create_async_engine(settings.ASYNC_DATABASE_URL)
    async with engine.begin() as conn:
        # create_all 只创建缺失的表，已存在的表不会被改动
        await conn.run_sync(
            Base.metadata.create_all,
            tables=[
                app.models.ai_chat.AiChatSession.__table__,
                app.models.ai_chat.AiChatMessage.__table__,
            ],
        )
    await engine.dispose()
    print("ai_chat_session / ai_chat_message created ok")


if __name__ == "__main__":
    asyncio.run(run())
