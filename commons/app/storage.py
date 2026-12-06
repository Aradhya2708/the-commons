"""Atomic SQLite snapshots, an append-only event history, and recorded frames
(compressed, one per tick, for replay: see frames.py)."""
import json
import sqlite3
from contextlib import closing, contextmanager


class Store:
    def __init__(self, path):
        self.path = str(path)
        with closing(self.connect()) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS world (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS credentials (digest TEXT PRIMARY KEY, agent TEXT UNIQUE NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    tick INTEGER NOT NULL, kind TEXT NOT NULL,
                    actor TEXT, audience TEXT, data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS frames (tick INTEGER PRIMARY KEY, data BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def transaction(self):
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def read(db):
        row = db.execute("SELECT data FROM world WHERE id=1").fetchone()
        return json.loads(row["data"]) if row else None

    @staticmethod
    def save(db, state):
        db.execute("INSERT OR REPLACE INTO world VALUES (1, ?)", (json.dumps(state),))

    @staticmethod
    def emit(db, state, kind, actor, data, audience=None):
        db.execute("INSERT INTO events(tick,kind,actor,audience,data) VALUES (?,?,?,?,?)",
                   (state["tick"], kind, actor, json.dumps(audience) if audience is not None else None, json.dumps(data)))

    @staticmethod
    def record_frame(db, tick, blob):
        db.execute("INSERT OR REPLACE INTO frames VALUES (?, ?)", (tick, blob))

    @staticmethod
    def frame_range(db):
        row = db.execute("SELECT MIN(tick) AS first, MAX(tick) AS last FROM frames").fetchone()
        return row["first"], row["last"]

    @staticmethod
    def frames(db, start, count):
        rows = db.execute("SELECT data FROM frames WHERE tick >= ? ORDER BY tick LIMIT ?", (start, count))
        return [row["data"] for row in rows]

    # Operator settings that are not part of the world (agents can never read them).
    @staticmethod
    def setting(db, key):
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    @staticmethod
    def set_setting(db, key, value):
        if value is None:
            db.execute("DELETE FROM settings WHERE key=?", (key,))
        else:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))
