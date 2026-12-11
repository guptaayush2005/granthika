"""Standalone MySQL 8+ connectivity and schema verification script."""
import os
import sys
from pathlib import Path
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.database import check_db_connection, engine  # noqa: E402


def main():
    info = check_db_connection()
    print("Database Connectivity:", info)
    if not info.get("connected"):
        print("FAILED: Unable to connect to MySQL. Check backend/.env credentials.")
        sys.exit(1)

    with engine.connect() as conn:
        tables = [row[0] for row in conn.execute(text("SHOW TABLES")).fetchall()]
        print(f"Found {len(tables)} tables:", ", ".join(sorted(tables)))
        if len(tables) < 30:
            print("WARNING: Run database/schema.sql and database/seed.sql first.")


if __name__ == "__main__":
    main()
