"""
db_helper.py
All SQLite operations for the mobile inventory app:
- schema creation
- upserting items from an uploaded DataFrame
- fast, indexed search / filter lookups
- summary metrics
- single-item delete / full wipe

Stock tiers (used by app.py for badges and filters):
    Out of Stock : quantity <= 0
    Low Stock    : 0 < quantity < LOW_STOCK_THRESHOLD
    Moderate     : LOW_STOCK_THRESHOLD <= quantity <= HEALTHY_STOCK_THRESHOLD
    Healthy      : quantity > HEALTHY_STOCK_THRESHOLD
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Optional

import pandas as pd

DB_PATH = "inventory.db"

# Keep these in sync with the badge thresholds used in app.py
LOW_STOCK_THRESHOLD = 5      # < this qty (and > 0) = Low Stock
HEALTHY_STOCK_THRESHOLD = 15  # > this qty = Healthy


@contextmanager
def get_connection(db_path: str = DB_PATH):
    """Yield a SQLite connection, always closing it afterward."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str = DB_PATH) -> None:
    """Create the items table and a name index if they don't already exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                item_name TEXT PRIMARY KEY,
                quantity REAL NOT NULL DEFAULT 0,
                price REAL NOT NULL DEFAULT 0,
                last_updated TEXT NOT NULL,
                updated_by TEXT
            )
            """
        )
        # Speeds up LIKE '%term%' style lookups on larger catalogs.
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_items_name ON items(item_name)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_items_quantity ON items(quantity)"
        )
        conn.commit()


def upsert_items(df: pd.DataFrame, db_path: str = DB_PATH, updated_by: Optional[str] = None) -> int:
    """
    Insert new items or overwrite existing ones (matched by item_name).
    Expects df with columns: item_name, quantity, price.
    Returns the number of rows written.
    """
    if df.empty:
        return 0

    required = {"item_name", "quantity", "price"}
    if not required.issubset(set(df.columns)):
        raise ValueError(f"DataFrame missing required columns: {required - set(df.columns)}")

    timestamp = datetime.now().isoformat(timespec="seconds")
    rows = [
        (
            str(row["item_name"]).strip(),
            float(row["quantity"]),
            float(row["price"]),
            timestamp,
            updated_by,
        )
        for _, row in df.iterrows()
        if str(row["item_name"]).strip() != ""
    ]

    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO items (item_name, quantity, price, last_updated, updated_by)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(item_name) DO UPDATE SET
                quantity = excluded.quantity,
                price = excluded.price,
                last_updated = excluded.last_updated,
                updated_by = excluded.updated_by
            """,
            rows,
        )
        conn.commit()

    return len(rows)


def get_all_items(db_path: str = DB_PATH) -> pd.DataFrame:
    """Return the full inventory table as a DataFrame, sorted by item_name."""
    with get_connection(db_path) as conn:
        df = pd.read_sql_query(
            "SELECT item_name, quantity, price, last_updated, updated_by "
            "FROM items ORDER BY item_name ASC",
            conn,
        )
    return df


def search_items(
    term: str = "",
    filter_type: str = "all",
    low_stock_threshold: float = LOW_STOCK_THRESHOLD,
    db_path: str = DB_PATH,
) -> pd.DataFrame:
    """
    Fast, indexed search + filter, resolved in SQL rather than in pandas.

    term: substring to match against item_name (case-insensitive).
    filter_type: one of "all", "low_stock", "out_of_stock".
    """
    query = (
        "SELECT item_name, quantity, price, last_updated, updated_by FROM items "
        "WHERE 1=1"
    )
    params: list = []

    if term:
        query += " AND item_name LIKE ? COLLATE NOCASE"
        params.append(f"%{term.strip()}%")

    if filter_type == "low_stock":
        query += " AND quantity > 0 AND quantity < ?"
        params.append(low_stock_threshold)
    elif filter_type == "out_of_stock":
        query += " AND quantity <= 0"
    # "all" -> no extra clause

    query += " ORDER BY item_name ASC"

    with get_connection(db_path) as conn:
        df = pd.read_sql_query(query, conn, params=params)
    return df


def delete_item(item_name: str, db_path: str = DB_PATH) -> None:
    """Delete a single item by name."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM items WHERE item_name = ?", (item_name,))
        conn.commit()


def clear_all_items(db_path: str = DB_PATH) -> None:
    """Wipe the entire inventory table. Use with caution."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM items")
        conn.commit()


def get_metrics(low_stock_threshold: float = LOW_STOCK_THRESHOLD, db_path: str = DB_PATH) -> dict:
    """Compute headline KPIs directly in SQL (no need to pull the full table)."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_unique_items,
                COALESCE(SUM(quantity), 0) AS total_quantity,
                COALESCE(SUM(quantity * price), 0) AS total_valuation,
                MAX(last_updated) AS last_updated
            FROM items
            """
        ).fetchone()

        low_stock_count = conn.execute(
            "SELECT COUNT(*) FROM items WHERE quantity > 0 AND quantity < ?",
            (low_stock_threshold,),
        ).fetchone()[0]

        out_of_stock_count = conn.execute(
            "SELECT COUNT(*) FROM items WHERE quantity <= 0"
        ).fetchone()[0]

    return {
        "total_unique_items": int(row["total_unique_items"] or 0),
        "total_quantity": float(row["total_quantity"] or 0.0),
        "total_valuation": float(row["total_valuation"] or 0.0),
        "last_updated": row["last_updated"],
        "low_stock_count": int(low_stock_count),
        "out_of_stock_count": int(out_of_stock_count),
    }
