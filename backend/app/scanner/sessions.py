"""Collection sessions: the user's successive additions, grouped until sent to AynPulse.

Since 0.33.0 (decision 2026-12-24) an agent may keep several collections *open* (draft /
collecting / ready) — one per post, each in its own tab — up to
`REPINTEL_SCANNER_MAX_OPEN_COLLECTIONS` (5), enforced by `create()` under an advisory lock
per account. `current()` returns the most recently changed open one, or creates one, for
clients that only know one collection. Counters are collection metrics only (how many
screenshots, URLs, items to review, reading in progress) — never analytical figures.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import case, desc, func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, NotFound
from app.db.models import ScannerCollectionItem, ScannerCollectionSession, ScannerVideoUpload

OPEN_STATUSES = ("draft", "collecting", "ready")


@dataclass(frozen=True)
class Counters:
    items: int = 0
    screenshots: int = 0
    urls: int = 0
    imports: int = 0
    needs_review: int = 0
    ready: int = 0
    failed: int = 0
    reading: int = 0        # screenshots waiting to be read or being read
    videos: int = 0         # screen recordings being sent or cut into images


def list_open(db: Session, account_id: uuid.UUID) -> list[ScannerCollectionSession]:
    """The agent's open collections, most recently changed first."""
    return list(db.scalars(select(ScannerCollectionSession).where(
        ScannerCollectionSession.account_id == account_id,
        ScannerCollectionSession.status.in_(OPEN_STATUSES))
        .order_by(ScannerCollectionSession.updated_at.desc(),
                  ScannerCollectionSession.created_at.desc())))


def _lock(db: Session, account_id: uuid.UUID) -> None:
    """Serialise collection creation per account (two tabs clicking at once)."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('scanner-open:' || :a))"),
               {"a": str(account_id)})


def create(db: Session, account_id: uuid.UUID) -> ScannerCollectionSession:
    """A new open collection (a new post to work on), within the per-agent limit."""
    _lock(db, account_id)
    limit = get_settings().scanner_max_open_collections
    if len(list_open(db, account_id)) >= limit:
        raise Conflict(f"At most {limit} collections can be open at once: send or cancel one",
                       code="too_many_open_collections")
    s = ScannerCollectionSession(account_id=account_id, status="draft")
    db.add(s)
    db.flush()
    return s


def current(db: Session, account_id: uuid.UUID) -> tuple[ScannerCollectionSession, bool]:
    """The most recently changed open collection, created if there is none.
    Returns (session, created)."""
    found = list_open(db, account_id)
    if found:
        return found[0], False
    _lock(db, account_id)
    found = list_open(db, account_id)         # another tab may have created it meanwhile
    if found:
        return found[0], False
    s = ScannerCollectionSession(account_id=account_id, status="draft")
    db.add(s)
    db.flush()
    return s, True


def get(db: Session, session_id: uuid.UUID) -> ScannerCollectionSession:
    s = db.get(ScannerCollectionSession, session_id)  # RLS: other accounts' rows are invisible
    if s is None:
        raise NotFound("Collection session not found")
    return s


def list_sessions(db: Session, *, limit: int, offset: int
                  ) -> tuple[list[ScannerCollectionSession], int]:
    total = db.scalar(select(func.count()).select_from(ScannerCollectionSession)) or 0
    rows = db.scalars(select(ScannerCollectionSession)
                      .order_by(ScannerCollectionSession.created_at.desc())
                      .limit(limit).offset(offset)).all()
    return list(rows), total


def rename(db: Session, s: ScannerCollectionSession, title: str) -> ScannerCollectionSession:
    s.title = title
    s.updated_at = datetime.now(UTC)
    return s


def set_brand(db: Session, s: ScannerCollectionSession, label: str | None) -> None:
    """The brand the agent says the collection is about (open collections only)."""
    if s.status not in OPEN_STATUSES:
        raise Conflict("Only an open collection can be changed", code="session_not_open")
    label = " ".join((label or "").split())[:120]
    s.brand_label = label or None
    s.updated_at = datetime.now(UTC)


def label_key(label: str) -> str:
    from app.collection.text import normalize_for_match
    return normalize_for_match(label)[:120]


def remember_brand(db: Session, label: str, account_id: uuid.UUID) -> None:
    """Keep a typed brand name for everyone's suggestions (on sending)."""
    from sqlalchemy.dialects.postgresql import insert

    from app.db.models import ScannerBrandLabel
    key = label_key(label)
    if not key:
        return
    db.execute(insert(ScannerBrandLabel).values(key=key, label=label, created_by=account_id)
               .on_conflict_do_update(index_elements=["key"], set_={
                   "uses": ScannerBrandLabel.uses + 1, "last_used_at": func.now()}))


def brand_suggestions(db: Session, q: str, limit: int = 300) -> list[str]:
    """Names already typed by agents: all of them alphabetically when `q` is empty (the list
    to scroll), else those starting with `q` first, then those containing it."""
    from app.db.models import ScannerBrandLabel
    b = ScannerBrandLabel
    key = label_key(q)
    if not key:
        return list(db.scalars(select(b.label).order_by(func.lower(b.label)).limit(limit)))
    rows = db.execute(select(b.label, b.key.startswith(key, autoescape=True).label("start"))
                      .where(b.key.contains(key, autoescape=True))
                      .order_by(desc("start"), b.uses.desc(), b.label)
                      .limit(limit)).all()
    return [r.label for r in rows]


def cancel(db: Session, s: ScannerCollectionSession) -> ScannerCollectionSession:
    if s.status not in OPEN_STATUSES:
        raise Conflict("Only an open collection can be cancelled", code="session_not_open")
    s.status = "cancelled"
    s.updated_at = datetime.now(UTC)
    return s


def counters(db: Session, session_ids: list[uuid.UUID]) -> dict[uuid.UUID, Counters]:
    if not session_ids:
        return {}
    i = ScannerCollectionItem

    def n(cond):  # noqa: ANN001, ANN202
        return func.count(case((cond, 1)))

    rows = db.execute(
        select(i.session_id, func.count(), n(i.source_type == "screenshot"),
               n(i.source_type == "url"), n(i.source_type == "import"),
               n(i.status == "needs_review"), n(i.status == "ready"), n(i.status == "failed"),
               n((i.source_type == "screenshot") & i.status.in_(("pending", "processing"))))
        .where(i.session_id.in_(session_ids)).group_by(i.session_id)
    ).all()
    v = ScannerVideoUpload
    videos = dict(db.execute(
        select(v.session_id, func.count())
        .where(v.session_id.in_(session_ids),
               v.status.in_(("uploading", "queued", "processing")))
        .group_by(v.session_id)).all())
    out = {sid: Counters(videos=videos.get(sid, 0)) for sid in session_ids}
    for r in rows:
        out[r[0]] = Counters(*r[1:], videos=videos.get(r[0], 0))
    return out
