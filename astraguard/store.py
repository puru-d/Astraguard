"""Persist incident snapshots and audit events as JSON in SQLite. No pickle input."""
import json
import sqlite3
from datetime import datetime, timezone
from .config import RUNTIME_DIR

class Store:
    def __init__(self, path=None):
        if path is None:
            RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
            path = RUNTIME_DIR / "incidents.sqlite"
        self.path = str(path)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, updated TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, incident_id TEXT, event TEXT, created TEXT)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=20)

    def save(self, record):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO incidents VALUES (?, ?, ?)", (record["id"], json.dumps(record), datetime.now(timezone.utc).isoformat()))

    def get(self, incident_id):
        with self.connect() as db:
            row = db.execute("SELECT snapshot FROM incidents WHERE id=?", (incident_id,)).fetchone()
        if row is None:
            raise KeyError(incident_id)
        return json.loads(row[0])

    def list(self):
        with self.connect() as db:
            rows = db.execute("SELECT snapshot FROM incidents ORDER BY updated DESC LIMIT 50").fetchall()
        return [json.loads(row[0]) for row in rows]

    def audit(self, incident_id, event):
        with self.connect() as db:
            db.execute("INSERT INTO audit (incident_id,event,created) VALUES (?,?,?)", (incident_id, json.dumps(event), datetime.now(timezone.utc).isoformat()))
