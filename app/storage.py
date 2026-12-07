import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "results.db"


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS submissions (
                id TEXT PRIMARY KEY,
                team_name TEXT,
                filename TEXT,
                created_at TEXT,
                processing_state TEXT,
                status TEXT,
                final_score REAL,
                payload_json TEXT
            )
            """
        )
        conn.commit()


def upsert_submission(
    sub_id: str,
    team_name: str,
    filename: str,
    processing_state: str,
    status: str,
    final_score: float,
    payload: Dict[str, Any],
) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO submissions (id, team_name, filename, created_at, processing_state, status, final_score, payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                processing_state=excluded.processing_state,
                status=excluded.status,
                final_score=excluded.final_score,
                payload_json=excluded.payload_json
            """,
            (
                sub_id,
                team_name,
                filename,
                now,
                processing_state,
                status,
                final_score,
                json.dumps(payload, ensure_ascii=False),
            ),
        )
        conn.commit()


def list_submissions() -> List[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM submissions ORDER BY created_at DESC").fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        payload = json.loads(r["payload_json"] or "{}")
        out.append({
            "id": r["id"],
            "team_name": r["team_name"],
            "filename": r["filename"],
            "created_at": r["created_at"],
            "processing_state": r["processing_state"],
            "status": r["status"],
            "final_score": r["final_score"],
            **payload,
        })
    return out


def get_submission(sub_id: str) -> Optional[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,)).fetchone()
    if not row:
        return None
    payload = json.loads(row["payload_json"] or "{}")
    return {
        "id": row["id"],
        "team_name": row["team_name"],
        "filename": row["filename"],
        "created_at": row["created_at"],
        "processing_state": row["processing_state"],
        "status": row["status"],
        "final_score": row["final_score"],
        **payload,
    }
