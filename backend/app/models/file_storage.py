from datetime import datetime

from sqlalchemy import Column, BigInteger, String, Integer, DateTime, func

from app.models.sys_user import Base


class FileStorage(Base):
    """通用文件存储表（文件导入功能）"""
    __tablename__ = "file_storage"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="自增ID")
    filename = Column(String(500), nullable=False, comment="原始文件名")
    file_ext = Column(String(50), nullable=True, comment="文件扩展名（小写含.）")
    file_type = Column(String(50), nullable=False, default="other", comment="文件分类(image/pdf/video/audio/text/archive/other)")
    file_size = Column(Integer, nullable=True, comment="文件大小(字节)")
    file_path = Column(String(1000), nullable=False, comment="磁盘存储相对路径")
    mime_type = Column(String(200), nullable=True, comment="MIME类型")
    created_by = Column(String(100), nullable=True, comment="上传人")
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="上传时间")
    description = Column(String(500), nullable=True, comment="备注描述")

    def to_dict(self):
        return {
            "id": self.id,
            "filename": self.filename,
            "file_ext": self.file_ext or "",
            "file_type": self.file_type,
            "file_size": self.file_size,
            "file_path": self.file_path,
            "mime_type": self.mime_type or "",
            "created_by": self.created_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "description": self.description or "",
        }
