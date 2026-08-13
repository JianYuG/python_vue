"""增量迁移：AI 多模型支持

- ai_chat_message 新增 model 列（记录每条助手回复所用的模型代码）
- 新建 ai_model 表（用户自定义模型，与内置的 deepseek/dashscope/hunyuan 互补）

用法（务必使用虚拟环境的 python）：
    cd backend
    .\venv\Scripts\python.exe migrate_ai_models.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.models.sys_user import Base
import app.models.ai_chat  # noqa: F401  确保新模型注册到 Base.metadata


async def run():
    engine = create_async_engine(settings.ASYNC_DATABASE_URL)
    async with engine.begin() as conn:
        # 1) ai_chat_message 加 model 列（幂等：已存在则跳过）
        col_check = await conn.execute(text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'ai_chat_message' AND column_name = 'model'"
        ))
        if not col_check.first():
            await conn.execute(text(
                "ALTER TABLE ai_chat_message ADD COLUMN model VARCHAR(100)"
            ))
            print("ai_chat_message.model column added")
        else:
            print("ai_chat_message.model column already exists")

        # 2) 创建 ai_model 表（create_all 会跳过已存在的表，不会改动其他表）
        await conn.run_sync(
            Base.metadata.create_all,
            tables=[app.models.ai_chat.AiModel.__table__],
        )
        print("ai_model table ensured")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
