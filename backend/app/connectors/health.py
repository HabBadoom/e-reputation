"""Platform-wide provider health (table `connector_health`), shown in the operator console.

Written by the collection and discovery when a provider refuses work (free-account
restrictions, exhausted credits, rejected key) and cleared when it answers normally again.
Never shown to clients.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

PROBLEMS = {"plan_restricted", "quota_exhausted", "auth_failed", "rate_limited"}


def note(db: Session, key: str, *, ok: bool, problem: str | None = None) -> None:
    """Record a normal answer (`ok`) or a lasting problem; transient errors are ignored."""
    if not ok and not problem:
        return
    with db.begin_nested():
        if ok:
            db.execute(text("""
                INSERT INTO connector_health (key, problem, problem_at, last_ok_at)
                VALUES (:k, NULL, NULL, now())
                ON CONFLICT (key) DO UPDATE SET problem = NULL, problem_at = NULL,
                  last_ok_at = now(), updated_at = now()"""), {"k": key})
        else:
            db.execute(text("""
                INSERT INTO connector_health (key, problem, problem_at)
                VALUES (:k, :p, now())
                ON CONFLICT (key) DO UPDATE SET problem = :p, problem_at = now(),
                  updated_at = now()"""), {"k": key, "p": (problem or "")[:300]})


def get(db: Session, key: str) -> dict | None:
    row = db.execute(text("SELECT problem, problem_at, last_ok_at FROM connector_health "
                          "WHERE key = :k"), {"k": key}).mappings().first()
    return dict(row) if row else None
