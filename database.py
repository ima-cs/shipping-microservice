import sqlite3
import os
from contextlib import closing
from pathlib import Path

DB_PATH = os.path.join(os.path.dirname(__file__), "db", "shipping.db")
SQL_DIR = Path(__file__).with_name("db")


def initialize_database():
    """Create and seed the database once, including on an empty Docker volume."""
    with closing(get_db()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'shipments'"
        ).fetchone()
        if table is None:
            conn.execute((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
            conn.execute((SQL_DIR / "seed.sql").read_text(encoding="utf-8"))


def get_db():
    """Return a SQLite connection with Row factory enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

