from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    JSON
)
from database import Base


class FileModel(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), unique=True, nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    content_type = Column(String(100), nullable=False)
    file_size = Column(Integer, nullable=False)
    description = Column(String(500), nullable=True)


class PendingFileOperation(Base):
    __tablename__ = "pending_file_operations"

    id = Column(Integer, primary_key=True, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)

    # rename, update_description, delete, merge, or convert
    operation = Column(String(50), nullable=False)

    file_id = Column(Integer, nullable=False, index=True)
    new_filename = Column(String(255), nullable=True)
    new_description = Column(String(500), nullable=True)

    # Stores file_ids for merge and target_format for conversion.
    operation_data = Column(JSON, nullable=True)

    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False, nullable=False)