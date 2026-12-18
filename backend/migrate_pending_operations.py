
from pathlib import Path
import sqlite3

# Project root directory (same as database.py)
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Existing database location
DATABASE_PATH = PROJECT_ROOT / "database" / "files_management.db"

print(f"Database location: {DATABASE_PATH}")

if not DATABASE_PATH.is_file():
    raise FileNotFoundError(
        f"Existing database not found: {DATABASE_PATH}"
    )

with sqlite3.connect(DATABASE_PATH) as connection:

    columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(pending_file_operations)"
        )
    }

    if not columns:
        raise RuntimeError(
            "pending_file_operations table does not exist. "
            "Check that this is the correct database."
        )

    if "operation_data" not in columns:
        connection.execute(
            "ALTER TABLE pending_file_operations "
            "ADD COLUMN operation_data JSON"
        )

        print("Successfully added operation_data column.")

    else:
        print("operation_data column already exists.")

print("Database migration completed.")
