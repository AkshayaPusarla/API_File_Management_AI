
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base


# =====================================================
# PROJECT AND DATABASE PATHS
# =====================================================

# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Database directory
DATABASE_DIR = PROJECT_ROOT / "database"

# Create database directory if it doesn't exist
DATABASE_DIR.mkdir(parents=True, exist_ok=True)

# Existing database file
DATABASE_PATH = DATABASE_DIR / "files_management.db"

# SQLite connection URL
DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"


# =====================================================
# DATABASE ENGINE
# =====================================================

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)


# =====================================================
# DATABASE SESSION
# =====================================================

sessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# =====================================================
# SQLALCHEMY BASE
# =====================================================

Base = declarative_base()


# =====================================================
# DATABASE DEPENDENCY
# =====================================================

def get_db():
    db = sessionLocal()

    try:
        yield db
    finally:
        db.close()


# =====================================================
# CREATE DATABASE TABLES
# =====================================================

def create_database_tables():
    # Import models so SQLAlchemy registers all tables.
    import model

    Base.metadata.create_all(bind=engine)


# Create tables when the application starts.
create_database_tables()
