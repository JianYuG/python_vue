"""
AI 对话接口（多供应商：DeepSeek / 阿里百炼 / 腾讯混元 + 用户自定义）

设计要点
- 会话与消息持久化到 PostgreSQL：ai_chat_session / ai_chat_message
- 会话按登录用户隔离（created_by = JWT 中的 username）
- 对话采用 SSE 流式返回，前端用 fetch + ReadableStream 逐字渲染
- 流式接口不使用 get_db 依赖：避免整段流式期间长时间占用连接池，
  改为在「取历史/存提问」和「存回复」两个时刻各开一次短会话
- 模型解析：优先查 ai_model 表（自定义），无命中再走内置三家配置
- 三家上游都走 OpenAI 兼容的 /chat/completions，统一一个 _stream_openai
"""
import json
from datetime import datetime
from typing import AsyncGenerator, List, Optional

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, validator
from sqlalchemy import select, delete, desc
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.result import Result
from app.core.security import decode_access_token
from app.models.ai_chat import AiChatMessage, AiChatSession, AiModel

router = APIRouter(prefix="/api/ai", tags=["AI对话"])

# 单条提问最大字符数
_MAX_CONTENT_LEN = 4000
# 会话列表最大返回条数
_MAX_SESSION_LIST = 100
# 会话标题取提问的前若干字
_TITLE_LEN = 30

_SYSTEM_PROMPT = (
    "你是「小Me」，一个友好、专业的中文 AI 助手。"
    "回答尽量简洁准确，条理清晰；涉及步骤时用有序列表，涉及代码时用 Markdown 代码块。"
    "不确定的内容要如实说明，不要编造。"
)

# 内置供应商标识 -> 中文显示名
_BUILTIN_PROVIDERS = {
    "deepseek": "DeepSeek",
    "dashscope": "阿里百炼",
    "hunyuan": "腾讯混元",
}

# 内置供应商主流模型列表（展开后供前端选择）
# - label: 前端下拉展示（必要时加简短注释）
# - supports_usage: 是否支持 stream_options.include_usage
# 说明：用户仍可通过 .env 中的 *_MODEL 变量强制覆盖默认模型，
#      该变量对应的代码必须在下方列表里才能生效，否则取列表第一个。
_BUILTIN_MODELS = {
    "deepseek": [
        {"model": "deepseek-chat",      "label": "DeepSeek-V3（推荐）",   "supports_usage": True},
        {"model": "deepseek-reasoner",  "label": "DeepSeek-R1 推理",      "supports_usage": True},
    ],
    "dashscope": [
        {"model": "qwen-max",           "label": "Qwen-Max",              "supports_usage": True},
        {"model": "qwen-plus",          "label": "Qwen-Plus",             "supports_usage": True},
        {"model": "qwen-turbo",         "label": "Qwen-Turbo（轻快）",    "supports_usage": True},
        {"model": "qwen-long",          "label": "Qwen-Long（长上下文）", "supports_usage": True},
        {"model": "qwen-coder-plus",    "label": "Qwen-Coder",            "supports_usage": True},
        {"model": "qwen-vl-max",        "label": "Qwen-VL-Max（多模态）", "supports_usage": True},
    ],
    "hunyuan": [
        {"model": "hunyuan-t1-latest",        "label": "Hunyuan-T1（深度推理 / Hy3）",       "supports_usage": False},
        {"model": "hunyuan-turbos-latest",    "label": "Hunyuan-TurboS（快思考）",            "supports_usage": False},
        {"model": "hunyuan-standard",         "label": "Hunyuan-Standard",                     "supports_usage": False},
        {"model": "hunyuan-lite",             "label": "Hunyuan-Lite（免费）",                 "supports_usage": False},
        {"model": "hunyuan-code",             "label": "Hunyuan-Code",                         "supports_usage": False},
        {"model": "hunyuan-large",            "label": "Hunyuan-Large（大参数量）",            "supports_usage": False},
        {"model": "hunyuan-functioncall",     "label": "Hunyuan-FunctionCall（工具调用）",     "supports_usage": False},
        {"model": "hunyuan-turbo-vision",     "label": "Hunyuan-Turbo-Vision（多模态）",       "supports_usage": False},
    ],
}


def _get_username(request: Request) -> str:
    """从请求头 Token 中提取用户名"""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return ""
    payload = decode_access_token(auth_header[7:])
    return payload.get("username", "") if payload else ""


# ─── 请求模型 ────────────────────────────────────────────────────────────────
class ChatReq(BaseModel):
    content: str = Field(..., min_length=1, max_length=_MAX_CONTENT_LEN, description="用户提问")
    session_id: Optional[int] = Field(default=None, description="会话ID，为空则新建会话")
    provider: Optional[str] = Field(default=None, description="供应商标识（为空则后端取默认）")
    model: Optional[str] = Field(default=None, description="模型代码")

    @validator("content")
    def _content_not_blank(cls, v):
        if not v.strip():
            raise ValueError("提问内容不能为空")
        return v


class RenameReq(BaseModel):
    title: str = Field(..., min_length=1, max_length=_TITLE_LEN * 4)

    @validator("title")
    def _title_not_blank(cls, v):
        if not v.strip():
            raise ValueError("会话标题不能为空")
        return v


class AddModelReq(BaseModel):
    provider: str = Field(..., min_length=1, max_length=40)
    provider_name: str = Field(..., min_length=1, max_length=60)
    model: str = Field(..., min_length=1, max_length=80)
    display_name: str = Field(..., min_length=1, max_length=100)
    base_url: str = Field(..., min_length=7, max_length=255)
    api_key: Optional[str] = Field(default=None, max_length=255)
    supports_usage: bool = True


# ─── 会话管理 ────────────────────────────────────────────────────────────────
@router.get("/sessions", summary="历史会话列表")
async def list_sessions(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    username = _get_username(request)
    sql = (
        select(AiChatSession)
        .where(AiChatSession.created_by == username)
        .order_by(desc(AiChatSession.updated_at))
        .limit(_MAX_SESSION_LIST)
    )
    rows = (await db.execute(sql)).scalars().all()
    return Result.ok(data=[r.to_dict() for r in rows])


@router.get("/sessions/{session_id}/messages", summary="获取会话消息")
async def list_messages(
    session_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    username = _get_username(request)
    sess = await _load_session(db, session_id, username)
    if not sess:
        return Result.error(code=404, message="会话不存在")

    sql = (
        select(AiChatMessage)
        .where(AiChatMessage.session_id == session_id)
        .order_by(AiChatMessage.id)
    )
    rows = (await db.execute(sql)).scalars().all()
    return Result.ok(data={
        "session": sess.to_dict(),
        "messages": [r.to_dict() for r in rows],
    })


@router.delete("/sessions/{session_id}", summary="删除会话")
async def remove_session(
    session_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    username = _get_username(request)
    sess = await _load_session(db, session_id, username)
    if not sess:
        return Result.error(code=404, message="会话不存在")

    await db.execute(delete(AiChatMessage).where(AiChatMessage.session_id == session_id))
    await db.execute(delete(AiChatSession).where(AiChatSession.id == session_id))
    return Result.ok(message="已删除")


@router.put("/sessions/{session_id}/title", summary="重命名会话")
async def rename_session(
    session_id: int,
    body: RenameReq,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    username = _get_username(request)
    sess = await _load_session(db, session_id, username)
    if not sess:
        return Result.error(code=404, message="会话不存在")

    sess.title = body.title.strip()[:_TITLE_LEN * 4]
    await db.flush()
    return Result.ok(data=sess.to_dict())


async def _load_session(db: AsyncSession, session_id: int, username: str) -> Optional[AiChatSession]:
    """按用户校验并加载会话，防止越权访问他人会话"""
    sql = select(AiChatSession).where(
        AiChatSession.id == session_id,
        AiChatSession.created_by == username,
    )
    return (await db.execute(sql)).scalars().first()


# ─── 模型管理 ────────────────────────────────────────────────────────────────
@router.get("/models", summary="可用模型列表（内置 + 自定义）")
async def list_models():
    builtin = []
    for code in ("deepseek", "dashscope", "hunyuan"):
        provider_name = _BUILTIN_PROVIDERS[code]
        base_url = _builtin_base_url(code)
        has_key = bool(_builtin_api_key(code))
        for m in _BUILTIN_MODELS.get(code, []):
            model_code = m["model"]
            builtin.append({
                "id": None,
                "provider": code,
                "provider_name": provider_name,
                "model": model_code,
                "display_name": f"{provider_name} · {m['label']}",
                "label": m["label"],
                "base_url": base_url,
                "api_key": _builtin_api_key(code),  # 仅传非空标记，不返回真实 key
                "supports_usage": bool(m.get("supports_usage", True)),
                "created_by": None,
                "source": "builtin",
                "has_key": has_key,
            })

    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(AiModel).order_by(AiModel.provider, AiModel.model)
            )
        ).scalars().all()
        custom = [r.to_dict() for r in rows]

    return Result.ok(data=builtin + custom)


@router.post("/models", summary="新增自定义模型")
async def add_model(body: AddModelReq, request: Request):
    username = _get_username(request)
    async with AsyncSessionLocal() as db:
        existing = (
            await db.execute(
                select(AiModel).where(
                    AiModel.provider == body.provider,
                    AiModel.model == body.model,
                )
            )
        ).scalars().first()
        if existing:
            return Result.error(message="已存在相同的自定义模型（同供应商同 model 代码）")
        row = AiModel(
            provider=body.provider.strip(),
            provider_name=body.provider_name.strip(),
            model=body.model.strip(),
            display_name=body.display_name.strip(),
            base_url=body.base_url.strip(),
            api_key=(body.api_key or "").strip() or None,
            supports_usage=body.supports_usage,
            created_by=username,
        )
        db.add(row)
        await db.flush()
        await db.refresh(row)
        data = row.to_dict()
        await db.commit()
        return Result.ok(data=data)


@router.delete("/models/{model_id}", summary="删除自定义模型")
async def delete_model(model_id: int):
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(AiModel).where(AiModel.id == model_id))
        ).scalars().first()
        if not row:
            return Result.error(code=404, message="模型不存在或为内置模型，不可删除")
        await db.execute(delete(AiModel).where(AiModel.id == model_id))
        await db.commit()
        return Result.ok(message="已删除")


def _builtin_api_key(provider: str) -> str:
    return {
        "deepseek": settings.DEEPSEEK_API_KEY,
        "dashscope": settings.DASHSCOPE_API_KEY,
        "hunyuan": settings.HUNYUAN_API_KEY,
    }.get(provider, "")


def _builtin_base_url(provider: str) -> str:
    return {
        "deepseek": settings.DEEPSEEK_BASE_URL,
        "dashscope": settings.DASHSCOPE_BASE_URL,
        "hunyuan": settings.HUNYUAN_BASE_URL,
    }.get(provider, "")


def _builtin_models(provider: str) -> List[dict]:
    """返回某内置供应商的主流模型列表；不存在则返回空列表"""
    return _BUILTIN_MODELS.get(provider, [])


def _default_model(provider: str) -> str:
    """内置供应商的默认模型代码

    优先取 .env 中用户显式覆盖的 *_MODEL（且必须在主流列表里），否则取列表第一个。
    """
    override = {
        "deepseek": settings.DEEPSEEK_MODEL,
        "dashscope": settings.DASHSCOPE_MODEL,
        "hunyuan": settings.HUNYUAN_MODEL,
    }.get(provider, "")
    candidates = [m["model"] for m in _builtin_models(provider)]
    if override and override in candidates:
        return override
    return candidates[0] if candidates else ""


def _lookup_builtin(provider: str, model: str) -> Optional[dict]:
    """按 (provider, model) 在内置列表里查找；命中返回 dict，否则 None"""
    for m in _builtin_models(provider):
        if m["model"] == model:
            return m
    return None


async def _resolve_model(
    db: AsyncSession,
    provider: Optional[str],
    model: Optional[str],
) -> dict:
    """解析最终调用参数 { provider, model, display_name, base_url, api_key, supports_usage }

    查找顺序：
      1. 数据库自定义记录（精确匹配 provider+model）
      2. 回退到内置三家之一
      3. 都未传 provider/model，默认 deepseek
    """
    provider = (provider or "").strip() or None
    model = (model or "").strip() or None

    if provider and model:
        row = (
            await db.execute(
                select(AiModel).where(
                    AiModel.provider == provider,
                    AiModel.model == model,
                )
            )
        ).scalars().first()
        if row:
            return {
                "provider": row.provider,
                "model": row.model,
                "display_name": row.display_name,
                "base_url": row.base_url,
                "api_key": row.api_key or _builtin_api_key(row.provider),
                "supports_usage": bool(row.supports_usage) if row.supports_usage is not None else True,
                "source": "custom",
            }

    target_provider = provider or "deepseek"
    if target_provider not in _BUILTIN_PROVIDERS:
        raise ValueError(f"不支持的供应商：{target_provider}")
    # 用户传了 model 代码：若在主流列表里则直接用，否则视为未知模型仍放行（让上游判定）
    # 用户未传 model：取 .env 覆盖或列表第一个
    if model:
        hit = _lookup_builtin(target_provider, model)
        target_model = model
        label = hit["label"] if hit else model
        supports_usage = bool(hit["supports_usage"]) if hit else True
    else:
        target_model = _default_model(target_provider)
        hit = _lookup_builtin(target_provider, target_model)
        label = hit["label"] if hit else target_model
        supports_usage = bool(hit["supports_usage"]) if hit else True
    return {
        "provider": target_provider,
        "model": target_model,
        "display_name": f"{_BUILTIN_PROVIDERS[target_provider]} · {label}",
        "base_url": _builtin_base_url(target_provider),
        "api_key": _builtin_api_key(target_provider),
        "supports_usage": supports_usage,
        "source": "builtin",
    }


# ─── 流式对话 ────────────────────────────────────────────────────────────────
def _sse(payload: dict) -> str:
    """打包为 SSE 数据帧（内容做 JSON 编码，换行不会破坏帧格式）"""
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


async def _prepare(username: str, req: ChatReq) -> dict:
    """流式开始前：校验/创建会话、载入历史、落库用户提问、解析模型

    返回 { session_id, title, messages, user_msg_id, model_info }
    """
    content = req.content.strip()
    async with AsyncSessionLocal() as db:
        # 解析模型配置
        model_info = await _resolve_model(db, req.provider, req.model)

        if req.session_id:
            sess = await _load_session(db, req.session_id, username)
            if not sess:
                raise ValueError("会话不存在")
        else:
            sess = AiChatSession(
                title=content[:_TITLE_LEN] or "新对话",
                created_by=username,
                msg_count=0,
            )
            db.add(sess)
            await db.flush()
            await db.refresh(sess)

        session_id = int(sess.id)

        # 取最近若干条历史（按 id 倒序取，再翻正）
        hist_sql = (
            select(AiChatMessage.role, AiChatMessage.content)
            .where(AiChatMessage.session_id == session_id)
            .order_by(desc(AiChatMessage.id))
            .limit(settings.AI_HISTORY_LIMIT)
        )
        hist_rows = (await db.execute(hist_sql)).all()
        history = [{"role": r, "content": c} for r, c in reversed(hist_rows)]

        # 首条提问兼作会话标题
        if not history and (not sess.title or sess.title == "新对话"):
            sess.title = content[:_TITLE_LEN]

        user_msg = AiChatMessage(session_id=session_id, role="user", content=content)
        db.add(user_msg)
        await db.flush()
        await db.refresh(user_msg)

        sess.msg_count = (sess.msg_count or 0) + 1
        sess.updated_at = datetime.now()

        result = {
            "session_id": session_id,
            "title": sess.title,
            "user_msg_id": int(user_msg.id),
            "model_info": model_info,
            "messages": (
                [{"role": "system", "content": _SYSTEM_PROMPT}]
                + history
                + [{"role": "user", "content": content}]
            ),
        }
        await db.commit()
        return result


async def _save_reply(
    session_id: int,
    content: str,
    tokens: Optional[int],
    model: Optional[str] = None,
) -> Optional[int]:
    """流式结束（或中断）后落库助手回复；内容为空则不落库"""
    if not content:
        return None
    async with AsyncSessionLocal() as db:
        msg = AiChatMessage(
            session_id=session_id,
            role="assistant",
            content=content,
            tokens=tokens,
            model=model,
        )
        db.add(msg)
        await db.flush()
        await db.refresh(msg)

        sess = (
            await db.execute(select(AiChatSession).where(AiChatSession.id == session_id))
        ).scalars().first()
        if sess:
            sess.msg_count = (sess.msg_count or 0) + 1
            sess.updated_at = datetime.now()

        msg_id = int(msg.id)
        await db.commit()
        return msg_id


# 通用上游错误码 -> 可读提示（按供应商做差异化文案）
_UPSTREAM_ERROR_HINTS = {
    "deepseek": {
        401: "DeepSeek API Key 无效，请检查 backend/.env 或自定义模型的 API Key",
        402: "DeepSeek 账户余额不足，请前往 platform.deepseek.com 充值",
        429: "请求过于频繁，已触发 DeepSeek 限流，请稍后重试",
    },
    "dashscope": {
        401: "阿里百炼 API Key 无效，请检查 DASHSCOPE_API_KEY 或自定义模型的 API Key",
        402: "阿里百炼账户余额不足，请前往百炼控制台充值",
        429: "请求过于频繁，已触发阿里百炼限流",
    },
    "hunyuan": {
        401: "腾讯混元鉴权失败，请检查 HUNYUAN_API_KEY 或 Secret 配置",
        402: "腾讯混元账户余额不足，请前往腾讯云控制台充值",
        429: "请求过于频繁，已触发腾讯混元限流",
    },
}


def _upstream_tip(provider: str, status: int, detail: str) -> str:
    """根据供应商 + 状态码返回可读错误提示，未知状态码返回空字符串让上层附原文"""
    custom = _UPSTREAM_ERROR_HINTS.get(provider, {}).get(status)
    if custom:
        return custom
    generic = {
        400: "请求格式有误，请稍后重试",
        422: "请求参数不合法，请稍后重试",
        500: "AI 服务异常，请稍后重试",
        503: "AI 服务繁忙，请稍后重试",
    }.get(status)
    return generic


async def _stream_openai(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: List[dict],
    supports_usage: bool,
) -> AsyncGenerator[dict, None]:
    """通用 OpenAI 兼容流式接口：yield {'delta': str} 或 {'usage': int}"""
    if not api_key:
        raise RuntimeError("未配置 API Key，请在 .env 或自定义模型配置中设置")
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    body = {"model": model, "messages": messages, "stream": True}
    if supports_usage:
        body["stream_options"] = {"include_usage": True}

    timeout = httpx.Timeout(settings.AI_TIMEOUT, connect=15.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", url, headers=headers, json=body) as resp:
            if resp.status_code != 200:
                raw = await resp.aread()
                detail = raw.decode("utf-8", errors="ignore")[:300]
                tip = _upstream_tip("", resp.status_code, detail)
                raise RuntimeError(tip or f"AI 接口返回 {resp.status_code}: {detail}")

            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    obj = json.loads(chunk)
                except json.JSONDecodeError:
                    continue

                usage = obj.get("usage")
                if usage and usage.get("completion_tokens"):
                    yield {"usage": int(usage["completion_tokens"])}

                for choice in obj.get("choices") or []:
                    piece = (choice.get("delta") or {}).get("content")
                    if piece:
                        yield {"delta": piece}


@router.post("/chat/stream", summary="流式对话")
async def chat_stream(body: ChatReq, request: Request):
    """SSE 流式对话

    事件帧类型：
    - meta  { session_id, title, user_msg_id, model, provider }  会话与模型信息，首帧
    - delta { content }                                         增量文本
    - done  { message_id }                                      正常结束
    - error { message }                                         出错（此前的 delta 仍已落库）
    """
    username = _get_username(request)

    try:
        prepared = await _prepare(username, body)
    except ValueError as e:
        # 提前把 str(e) 求值：Python 3.8+ 在 except 块退出时会删除局部变量 e，
        # 若闭包生成器延后引用 str(e) 会抛 NameError。
        err_msg = str(e)
        async def _bad():
            yield _sse({"type": "error", "message": err_msg})
        return StreamingResponse(_bad(), media_type="text/event-stream")

    model_info = prepared["model_info"]

    async def _gen():
        parts: List[str] = []
        tokens: Optional[int] = None
        err: Optional[str] = None

        yield _sse({
            "type": "meta",
            "session_id": prepared["session_id"],
            "title": prepared["title"],
            "user_msg_id": prepared["user_msg_id"],
            "model": model_info["model"],
            "provider": model_info["provider"],
            "model_display_name": model_info["display_name"],
        })

        try:
            async for item in _stream_openai(
                base_url=model_info["base_url"],
                api_key=model_info["api_key"],
                model=model_info["model"],
                messages=prepared["messages"],
                supports_usage=model_info["supports_usage"],
            ):
                if "usage" in item:
                    tokens = item["usage"]
                    continue
                piece = item["delta"]
                parts.append(piece)
                yield _sse({"type": "delta", "content": piece})
        except httpx.TimeoutException:
            err = "AI 响应超时，请重试或换个更简短的问题"
        except RuntimeError as e:
            # _stream_openai 抛出的上游错误，已是可读提示
            msg = str(e)
            # 若是通用错误（未匹配到供应商差异化），补上前缀
            if not any(hint in msg for hint in (
                "余额不足", "无效", "限流", "鉴权失败", "格式有误", "不合法", "繁忙", "异常",
            )):
                msg = f"AI 服务异常: {msg}"
            err = msg[:300]
        except Exception as e:  # 网络异常 / 客户端断开
            err = f"AI 服务异常: {str(e)[:200]}"
        finally:
            # 无论正常结束、报错还是客户端中断，都把已生成的内容落库（带模型信息）
            msg_id = await _save_reply(
                prepared["session_id"],
                "".join(parts),
                tokens,
                model=model_info["model"],
            )

        if err:
            yield _sse({"type": "error", "message": err})
        else:
            yield _sse({"type": "done", "message_id": msg_id})

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 避免 nginx 缓冲导致「一次性吐出」
        },
    )
