import mimetypes
import os
import uuid
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, Depends, Request, UploadFile, File, Query
from fastapi.responses import FileResponse
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.result import Result
from app.core.security import decode_access_token
from app.models.file_storage import FileStorage

router = APIRouter(prefix="/api/files", tags=["文件管理"])

# 文件存储目录（与附件目录分开，单独存放）
_BASE_DIR = Path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
STORAGE_DIR = _BASE_DIR / "file_storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

# 浏览器可直接预览的 MIME 前缀 / 类型
_BROWSER_PREVIEWABLE_MIME = {
    # 图片
    "image/jpeg", "image/png", "image/gif", "image/webp", "image/svg+xml", "image/bmp",
    # PDF
    "application/pdf",
    # 视频
    "video/mp4", "video/webm", "video/ogg",
    # 音频
    "audio/mpeg", "audio/ogg", "audio/wav", "audio/webm",
    # 纯文本
    "text/plain", "text/html", "text/css", "text/javascript",
    "application/json", "application/xml", "text/xml", "text/csv",
}


def _get_username(request: Request) -> str:
    """从请求头 Token 中提取用户名"""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return ""
    payload = decode_access_token(auth_header[7:])
    return payload.get("username", "") if payload else ""


def _classify_file(mime: str, ext: str) -> str:
    """根据 MIME 类型分类文件"""
    if mime.startswith("image/"):
        return "image"
    if mime == "application/pdf":
        return "pdf"
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    if mime.startswith("text/") or mime in ("application/json", "application/xml"):
        return "text"
    archive_exts = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"}
    if ext in archive_exts:
        return "archive"
    doc_exts = {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"}
    if ext in doc_exts:
        return "document"
    return "other"


def _is_previewable(mime: str) -> bool:
    """浏览器是否可直接预览"""
    return mime in _BROWSER_PREVIEWABLE_MIME or mime.startswith("text/")


@router.post("/upload", summary="上传文件（支持任意格式）")
async def upload_files(
    files: List[UploadFile] = File(...),
    description: Optional[str] = Query(None, description="文件备注"),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
):
    """上传一个或多个文件，支持任意格式，无大小限制（建议 < 500MB）"""
    username = _get_username(request)
    uploaded = []

    for f in files:
        content = await f.read()
        original_name = f.filename or "unknown"
        ext = Path(original_name).suffix.lower()

        # 获取 MIME 类型（优先用客户端上报，再猜测）
        mime = f.content_type or ""
        if not mime or mime == "application/octet-stream":
            guessed, _ = mimetypes.guess_type(original_name)
            mime = guessed or "application/octet-stream"

        file_type = _classify_file(mime, ext)

        # 生成唯一文件名保存到磁盘
        unique_name = f"{uuid.uuid4().hex}{ext}"
        save_path = STORAGE_DIR / unique_name
        with open(save_path, "wb") as fp:
            fp.write(content)

        record = FileStorage(
            filename=original_name,
            file_ext=ext or None,
            file_type=file_type,
            file_size=len(content),
            file_path=f"file_storage/{unique_name}",
            mime_type=mime,
            created_by=username or None,
            description=description or None,
        )
        db.add(record)
        await db.flush()
        await db.refresh(record)

        item = record.to_dict()
        item["previewable"] = _is_previewable(mime)
        uploaded.append(item)

    return Result.ok(data=uploaded, message=f"成功上传 {len(uploaded)} 个文件")


@router.get("/list", summary="获取文件列表")
async def list_files(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    file_type: Optional[str] = Query(None, description="文件类型筛选"),
    keyword: Optional[str] = Query(None, description="文件名关键字搜索"),
    db: AsyncSession = Depends(get_db),
):
    """分页查询文件列表"""
    stmt = select(FileStorage)
    if file_type:
        stmt = stmt.where(FileStorage.file_type == file_type)
    if keyword:
        stmt = stmt.where(FileStorage.filename.ilike(f"%{keyword}%"))
    stmt = stmt.order_by(desc(FileStorage.created_at))

    # 总数
    from sqlalchemy import func as sqlfunc
    count_stmt = select(sqlfunc.count()).select_from(stmt.subquery())
    total_result = await db.execute(count_stmt)
    total = total_result.scalar() or 0

    # 分页
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    rows = result.scalars().all()

    items = []
    for row in rows:
        item = row.to_dict()
        item["previewable"] = _is_previewable(row.mime_type or "")
        items.append(item)

    return Result.ok(data={
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/download/{file_id}", summary="下载/预览文件")
async def download_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
):
    """下载或在浏览器内预览文件"""
    stmt = select(FileStorage).where(FileStorage.id == file_id)
    result = await db.execute(stmt)
    record = result.scalar_one_or_none()
    if not record:
        return Result.bad_request(message="文件不存在")

    file_abs = _BASE_DIR / record.file_path
    if not file_abs.exists():
        return Result.bad_request(message="文件已被删除或不存在")

    mime = record.mime_type or "application/octet-stream"
    if _is_previewable(mime):
        return FileResponse(
            path=str(file_abs),
            media_type=mime,
            filename=record.filename,
            content_disposition_type="inline",
        )
    else:
        return FileResponse(
            path=str(file_abs),
            media_type=mime,
            filename=record.filename,
            content_disposition_type="attachment",
        )


@router.delete("/{file_id}", summary="删除文件")
async def delete_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
):
    """删除文件记录及磁盘文件"""
    stmt = select(FileStorage).where(FileStorage.id == file_id)
    result = await db.execute(stmt)
    record = result.scalar_one_or_none()
    if not record:
        return Result.bad_request(message="文件不存在")

    file_abs = _BASE_DIR / record.file_path
    if file_abs.exists():
        try:
            file_abs.unlink()
        except Exception:
            pass

    await db.delete(record)
    await db.flush()
    return Result.ok(message="删除成功")
