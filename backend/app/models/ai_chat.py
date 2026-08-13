from sqlalchemy import Column, BigInteger, String, Integer, Text, DateTime, Boolean, func, Index

from app.models.sys_user import Base


class AiChatSession(Base):
    """AI 对话会话表"""
    __tablename__ = "ai_chat_session"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="会话ID")
    title = Column(String(200), nullable=False, server_default="新对话", comment="会话标题（取首条提问前若干字）")
    created_by = Column(String(100), nullable=True, comment="所属用户名")
    msg_count = Column(Integer, nullable=False, server_default="0", comment="消息条数")
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), comment="最后活跃时间")

    __table_args__ = (
        Index("idx_ai_session_user_time", "created_by", "updated_at"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title or "新对话",
            "msg_count": self.msg_count or 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class AiChatMessage(Base):
    """AI 对话消息表"""
    __tablename__ = "ai_chat_message"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="消息ID")
    session_id = Column(BigInteger, nullable=False, comment="所属会话ID")
    role = Column(String(20), nullable=False, comment="角色: user / assistant")
    content = Column(Text, nullable=False, comment="消息内容")
    tokens = Column(Integer, nullable=True, comment="本条消息 token 数（回复才有）")
    model = Column(String(100), nullable=True, comment="生成本条回复的模型代码（仅 assistant）")
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="创建时间")

    __table_args__ = (
        Index("idx_ai_message_session", "session_id", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content or "",
            "model": self.model or None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AiModel(Base):
    """用户自定义的 AI 模型（补充内置的 deepseek/dashscope/hunyuan）

    每条记录代表一个可选的模型：前端下拉里能看到、流式调用时能解析出来。
    - provider: 供应商标识（用户自定义命名，用于分组显示与 .env key 匹配）
    - model: 具体模型代码（上游接口要求的值，如 gpt-4o-mini、qwen-plus、hunyuan-lite）
    - base_url: OpenAI 兼容的 base_url（如 https://api.deepseek.com/v1）
    - api_key: 可空。空时走 settings 里 <PROVIDER>_API_KEY；填了则覆盖内置配置。
    """
    __tablename__ = "ai_model"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="主键")
    provider = Column(String(40), nullable=False, comment="供应商标识")
    provider_name = Column(String(60), nullable=False, comment="供应商中文名（显示用）")
    model = Column(String(80), nullable=False, comment="上游要求的模型代码")
    display_name = Column(String(100), nullable=False, comment="下拉框显示名称")
    base_url = Column(String(255), nullable=False, comment="OpenAI 兼容 base_url")
    api_key = Column(String(255), nullable=True, comment="API Key，可空则走 .env 配置")
    supports_usage = Column(Boolean, nullable=False, server_default="1", comment="是否支持 stream_options.include_usage")
    created_by = Column(String(100), nullable=True, comment="创建人")
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="创建时间")

    __table_args__ = (
        Index("idx_ai_model_provider_code", "provider", "model", unique=True),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "provider": self.provider,
            "provider_name": self.provider_name,
            "model": self.model,
            "display_name": self.display_name,
            "base_url": self.base_url,
            "api_key": self.api_key or "",
            "supports_usage": bool(self.supports_usage) if self.supports_usage is not None else True,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "source": "custom",
        }
