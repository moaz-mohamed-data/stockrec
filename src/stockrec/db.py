"""SQLite storage so imports and reconciliation runs survive between commands."""

from __future__ import annotations

import sqlite3
from typing import Iterable, List, Tuple

from .models import Finding, ImportIssue, StockLine

SCHEMA = """
CREATE TABLE IF NOT EXISTS stock_lines (
    source      TEXT NOT NULL CHECK (source IN ('system', 'count')),
    batch_id    INTEGER NOT NULL,
    sku         TEXT NOT NULL,
    location    TEXT NOT NULL,
    qty         REAL NOT NULL,
    uom         TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    unit_value  REAL,
    source_row  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_stock_key ON stock_lines (source, batch_id, sku, location);

CREATE TABLE IF NOT EXISTS batches (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT NOT NULL,
    filename   TEXT NOT NULL,
    imported_at TEXT NOT NULL DEFAULT (datetime('now')),
    rows_ok    INTEGER NOT NULL,
    rows_bad   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS import_issues (
    batch_id INTEGER NOT NULL,
    row      INTEGER NOT NULL,
    code     TEXT NOT NULL,
    message  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ran_at      TEXT NOT NULL DEFAULT (datetime('now')),
    system_batch INTEGER NOT NULL,
    count_batch  INTEGER NOT NULL,
    abs_tol     REAL NOT NULL,
    pct_tol     REAL NOT NULL,
    findings    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS findings (
    run_id       INTEGER NOT NULL,
    sku          TEXT NOT NULL,
    location     TEXT NOT NULL,
    code         TEXT NOT NULL,
    severity     TEXT NOT NULL,
    system_qty   REAL,
    counted_qty  REAL,
    uom          TEXT,
    variance     REAL,
    variance_pct REAL,
    value_impact REAL,
    notes        TEXT NOT NULL DEFAULT ''
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def save_batch(
    conn: sqlite3.Connection,
    source: str,
    filename: str,
    lines: Iterable[StockLine],
    issues: Iterable[ImportIssue],
) -> int:
    lines, issues = list(lines), list(issues)
    with conn:
        cur = conn.execute(
            "INSERT INTO batches (source, filename, rows_ok, rows_bad) VALUES (?, ?, ?, ?)",
            (source, filename, len(lines), len(issues)),
        )
        batch_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO stock_lines (source, batch_id, sku, location, qty, uom, description, unit_value, source_row)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(source, batch_id, l.sku, l.location, l.qty, l.uom, l.description, l.unit_value, l.source_row)
             for l in lines],
        )
        conn.executemany(
            "INSERT INTO import_issues (batch_id, row, code, message) VALUES (?, ?, ?, ?)",
            [(batch_id, i.row, i.code, i.message) for i in issues],
        )
    return batch_id


def latest_batch(conn: sqlite3.Connection, source: str) -> int:
    row = conn.execute("SELECT MAX(id) AS id FROM batches WHERE source = ?", (source,)).fetchone()
    if row is None or row["id"] is None:
        raise LookupError(f"no {source} data imported yet; run import-{source} first")
    return row["id"]


def load_lines(conn: sqlite3.Connection, source: str, batch_id: int) -> List[StockLine]:
    rows = conn.execute(
        "SELECT sku, location, qty, uom, description, unit_value, source_row FROM stock_lines"
        " WHERE source = ? AND batch_id = ? ORDER BY source_row",
        (source, batch_id),
    ).fetchall()
    return [StockLine(r["sku"], r["location"], r["qty"], r["uom"], r["description"], r["unit_value"],
                      r["source_row"]) for r in rows]


def save_run(
    conn: sqlite3.Connection,
    system_batch: int,
    count_batch: int,
    abs_tol: float,
    pct_tol: float,
    findings: List[Finding],
) -> int:
    with conn:
        cur = conn.execute(
            "INSERT INTO runs (system_batch, count_batch, abs_tol, pct_tol, findings) VALUES (?, ?, ?, ?, ?)",
            (system_batch, count_batch, abs_tol, pct_tol, len(findings)),
        )
        run_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO findings (run_id, sku, location, code, severity, system_qty, counted_qty, uom,"
            " variance, variance_pct, value_impact, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(run_id, f.sku, f.location, f.code, f.severity, f.system_qty, f.counted_qty, f.uom, f.variance,
              f.variance_pct, f.value_impact, "; ".join(f.notes)) for f in findings],
        )
    return run_id


def issues_for(conn: sqlite3.Connection, batch_id: int) -> List[Tuple[int, str, str]]:
    rows = conn.execute(
        "SELECT row, code, message FROM import_issues WHERE batch_id = ? ORDER BY row", (batch_id,)
    ).fetchall()
    return [(r["row"], r["code"], r["message"]) for r in rows]
