"""Mémoire opérationnelle locale des missions DarkCodex.

Les expériences sont stockées dans SQLite dans le projet, jamais dans Git.
Seules les expériences explicitement qualifiées sont proposées au moteur.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_RELATIVE_PATH = Path(".darkcodex") / "memory" / "missions.sqlite3"
MAX_CONTENT = 8000
MAX_QUERY_RESULTS = 8
_SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|password|passwd|secret)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: str) -> str:
    text = str(value or "")[:MAX_CONTENT]
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[SECRET REDACTED]", text)
    return text


def db_path(project: Path) -> Path:
    return Path(project).resolve() / DB_RELATIVE_PATH


def _connect(project: Path) -> sqlite3.Connection:
    path = db_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS mission_experiences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            task_id TEXT NOT NULL DEFAULT '',
            step_id TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL,
            outcome TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            evidence TEXT NOT NULL DEFAULT '',
            fingerprint TEXT NOT NULL UNIQUE
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_mission_experiences_task ON mission_experiences(task_id)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_mission_experiences_category ON mission_experiences(category, outcome)")
    return connection


def record_event(
    project: Path,
    category: str,
    outcome: str,
    title: str,
    content: str,
    *,
    task_id: str = "",
    step_id: str = "",
    evidence: str = "",
) -> bool:
    """Enregistre une décision, erreur, solution validée ou délégation."""
    allowed = {
        "decision": {"approved", "rejected"},
        "error": {"observed", "resolved", "unresolved"},
        "solution": {"validated", "rejected"},
        "delegation": {"completed", "failed"},
        "strategy": {"success", "failure"},
    }
    if category not in allowed or outcome not in allowed[category]:
        raise ValueError("Catégorie ou résultat de mémoire non autorisé.")
    safe_title = _clean(title).strip()[:240]
    safe_content = _clean(content).strip()
    safe_evidence = _clean(evidence).strip()[:2000]
    if not safe_title or not safe_content:
        return False
    identity = "\\0".join((task_id, step_id, category, outcome, safe_title, safe_content))
    fingerprint = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    with _connect(project) as connection:
        cursor = connection.execute(
            """INSERT OR IGNORE INTO mission_experiences
               (created_at, task_id, step_id, category, outcome, title, content, evidence, fingerprint)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (_now(), task_id[:80], step_id[:80], category, outcome, safe_title,
             safe_content, safe_evidence, fingerprint),
        )
        return cursor.rowcount == 1


def _tokens(text: str) -> set[str]:
    return {token.lower() for token in re.findall(r"[\w+#.-]{3,}", text, flags=re.UNICODE)}


def search(project: Path, query: str, limit: int = MAX_QUERY_RESULTS) -> list[dict[str, Any]]:
    """Recherche locale par pertinence lexicale, sans service distant."""
    terms = _tokens(query)
    if not terms:
        return []
    with _connect(project) as connection:
        rows = connection.execute(
            """SELECT id, created_at, task_id, step_id, category, outcome,
                      title, content, evidence
               FROM mission_experiences
               WHERE category = 'solution' AND outcome = 'validated'
                  OR category = 'error' AND outcome = 'resolved'
                  OR category = 'decision' AND outcome = 'approved'
                  OR category = 'delegation' AND outcome = 'completed'
               ORDER BY id DESC LIMIT 500"""
        ).fetchall()
    ranked = []
    for row in rows:
        item = dict(row)
        haystack = _tokens(" ".join((item["title"], item["content"], item["evidence"])))
        score = len(terms & haystack)
        if score:
            item["score"] = score
            ranked.append(item)
    ranked.sort(key=lambda item: (item["score"], item["id"]), reverse=True)
    return ranked[:max(1, min(int(limit), MAX_QUERY_RESULTS))]


def recent(project: Path, limit: int = 20) -> list[dict[str, Any]]:
    with _connect(project) as connection:
        rows = connection.execute(
            """SELECT id, created_at, task_id, step_id, category, outcome,
                      title, content, evidence
               FROM mission_experiences ORDER BY id DESC LIMIT ?""",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    return [dict(row) for row in rows]


def context_for(project: Path, query: str, limit: int = 6) -> str:
    items = search(project, query, limit)
    if not items:
        return ""
    blocks = []
    for item in items:
        blocks.append(
            f"- [{item['category']}/{item['outcome']}] {item['title']}\n"
            f"  Expérience : {item['content'][:1600]}\n"
            f"  Preuve : {item['evidence'][:400] or 'non fournie'}"
        )
    return "\n".join(blocks)


def resolve_step_errors(project: Path, task_id: str, step_id: str, resolution: str, evidence: str = "") -> bool:
    """Ajoute une résolution uniquement si cette étape avait une erreur observée."""
    with _connect(project) as connection:
        previous = connection.execute(
            """SELECT title, content FROM mission_experiences
               WHERE task_id = ? AND step_id = ? AND category = 'error'
                 AND outcome = 'observed' LIMIT 1""",
            (task_id[:80], step_id[:80]),
        ).fetchone()
    if previous is None:
        return False
    return record_event(
        project, "error", "resolved",
        "Erreur résolue : " + previous["title"],
        _clean(resolution), task_id=task_id, step_id=step_id, evidence=evidence,
    )


def stats(project: Path) -> dict[str, int]:
    with _connect(project) as connection:
        rows = connection.execute(
            "SELECT category, COUNT(*) AS total FROM mission_experiences GROUP BY category"
        ).fetchall()
    return {row["category"]: row["total"] for row in rows}
