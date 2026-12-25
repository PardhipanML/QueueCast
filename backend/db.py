"""Tiny database layer: SQLite by default, MySQL optional.

Queries are written with '?' placeholders; they are converted for MySQL.
"""
import sqlite3
from urllib.parse import urlparse
from . import config

_IS_MYSQL = config.DATABASE_URL.startswith("mysql")


def connect():
    if _IS_MYSQL:
        import mysql.connector
        u = urlparse(config.DATABASE_URL)
        return mysql.connector.connect(
            host=u.hostname or "localhost", port=u.port or 3306,
            user=u.username, password=u.password or "",
            database=u.path.lstrip("/"),
        )
    path = config.DATABASE_URL.replace("sqlite:///", "", 1)
    if not path.startswith("/") and ":" not in path:
        path = str(config.BASE_DIR / path)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _sql(q):
    return q.replace("?", "%s") if _IS_MYSQL else q


def query(q, args=(), one=False):
    conn = connect()
    try:
        cur = conn.cursor(dictionary=True) if _IS_MYSQL else conn.cursor()
        cur.execute(_sql(q), args)
        rows = [dict(r) for r in cur.fetchall()]
        return (rows[0] if rows else None) if one else rows
    finally:
        conn.close()


def execute(q, args=()):
    """Run one write statement, return last inserted id."""
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(_sql(q), args)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def executemany(q, rows):
    conn = connect()
    try:
        cur = conn.cursor()
        cur.executemany(_sql(q), rows)
        conn.commit()
    finally:
        conn.close()


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS Users (
  user_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS Locations (
  location_id INTEGER PRIMARY KEY AUTOINCREMENT,
  location_name TEXT NOT NULL,
  category TEXT NOT NULL,
  address TEXT NOT NULL,
  default_rate REAL NOT NULL DEFAULT 0.4
);
CREATE TABLE IF NOT EXISTS Queue_Checkins (
  checkin_id INTEGER PRIMARY KEY AUTOINCREMENT,
  location_id INTEGER NOT NULL REFERENCES Locations(location_id),
  user_id INTEGER REFERENCES Users(user_id),
  people_ahead INTEGER NOT NULL,
  wait_so_far INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_checkin_loc_time ON Queue_Checkins(location_id, created_at);
CREATE TABLE IF NOT EXISTS Reports (
  report_id INTEGER PRIMARY KEY AUTOINCREMENT,
  location_id INTEGER NOT NULL REFERENCES Locations(location_id),
  user_id INTEGER REFERENCES Users(user_id),
  report_type TEXT NOT NULL CHECK (report_type IN ('confirm','dispute')),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS Historical_Data (
  location_id INTEGER NOT NULL REFERENCES Locations(location_id),
  day_of_week INTEGER NOT NULL,
  time_slot TEXT NOT NULL,
  average_wait REAL NOT NULL,
  sample_count INTEGER NOT NULL,
  PRIMARY KEY (location_id, day_of_week, time_slot)
);
"""


def init_db():
    """Create tables (SQLite only; for MySQL run database/schema.sql)."""
    if _IS_MYSQL:
        return
    conn = connect()
    try:
        conn.executescript(SQLITE_SCHEMA)
        conn.commit()
    finally:
        conn.close()
