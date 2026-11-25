
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean
)

from database import Base


# =====================================================
# FILE MODEL
# =====================================================

class FileModel(Base):
    __tablename__ = "files"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    filename = Column(
        String(255),
        unique=True,
        nullable=False
    )

    original_filename = Column(
        String(255),
        nullable=False
    )

    file_path = Column(
        String(500),
        nullable=False
    )

    content_type = Column(
        String(100),
        nullable=False
    )

    file_size = Column(
        Integer,
        nullable=False
    )

    description = Column(
        String(500),
        nullable=True
    )


# =====================================================
# PENDING FILE OPERATION MODEL
# =====================================================

class PendingFileOperation(Base):
    __tablename__ = "pending_file_operations"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # SHA-256 hash of the confirmation token
    token_hash = Column(
        String(64),
        unique=True,
        nullable=False,
        index=True
    )

    # rename, update_description, or delete
    operation = Column(
        String(50),
        nullable=False
    )

    # ID of the file being modified
    file_id = Column(
        Integer,
        nullable=False,
        index=True
    )

    # Proposed new filename
    new_filename = Column(
        String(255),
        nullable=True
    )

    # Proposed new description
    new_description = Column(
        String(500),
        nullable=True
    )

    # Confirmation token expiration time
    expires_at = Column(
        DateTime,
        nullable=False
    )

    # Prevent reuse of confirmation tokens
    used = Column(
        Boolean,
        default=False,
        nullable=False
    )
