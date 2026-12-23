"""Screen recordings (0.32.0): upload in parts, cut into screenshots, delete the video.

An agent records the screen of a phone while scrolling a post's comments and imports the
video. It is sent in parts (`scanner_video_part_bytes`, 8 MB) so a dropped mobile connection
only resends the missing parts. Once every part is in, the `scanner.video` job (worker):
  1. joins the parts into a temporary file and cuts it into still images in a child process
     with CPU-time and memory limits (`app.scanner.video_cut`, FFmpeg through PyAV);
  2. adds each image to the collection as a screenshot (`uploads.add_screenshots`: sanitised,
     duplicates refused, read by the vision model like any capture), named with the time in
     the video and the capture time, so relative times ("3 h") become dates;
  3. deletes the parts: only the images are kept (30-day retention, as screenshots).

Limits (settings): 300 MB, 5 minutes, 80 images per video. Parts of uploads left unfinished
or failed are deleted by the daily maintenance after `STALE_HOURS`.
"""

import json
import logging
import math
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound
from app.db.models import ScannerCollectionSession, ScannerVideoUpload
from app.db.session import session_scope, set_scanner_context
from app.jobs import queue
from app.scanner.extraction import dates
from app.scanner.sessions import OPEN_STATUSES
from app.scanner.storage import StorageError, get_storage
from app.scanner.uploads import StorageUnavailable, clean_filename, require_open

log = logging.getLogger("repintel.scanner.videos")
JOB_KIND = "scanner.video"
STALE_HOURS = 24
EXTENSIONS = {"mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/quicktime",
              "webm": "video/webm", "mkv": "video/x-matroska"}
ADD_BATCH = 10


class VideoRejected(AppError):
    status_code = 422
    code = "unsupported_video"


def _key(v: ScannerVideoUpload, n: int) -> str:
    return f"scanner/{v.account_id}/{v.session_id}/videos/{v.id}/part-{n:05d}"


def _sniff(head: bytes) -> bool:
    """MP4 / MOV (an ISO box such as `ftyp` at offset 4) or WebM / Matroska (EBML)."""
    return (len(head) >= 12 and head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free"))\
        or head[:4] == b"\x1a\x45\xdf\xa3"


# ---- upload (API) --------------------------------------------------------------------------
def start(db: Session, s: ScannerCollectionSession, *, filename: str, size_bytes: int,
          mime_type: str | None) -> ScannerVideoUpload:
    cfg = get_settings()
    require_open(s)
    if not cfg.scanner_video_enabled:
        raise VideoRejected("Video import is turned off", code="videos_disabled")
    name = clean_filename(filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in EXTENSIONS:
        raise VideoRejected("Not an MP4, MOV or WebM video", code="unsupported_video")
    if size_bytes <= 0:
        raise VideoRejected("The file is empty", code="empty_file")
    if size_bytes > cfg.scanner_video_max_bytes:
        raise VideoRejected("The video is too large", code="video_too_large")
    part = cfg.scanner_video_part_bytes
    v = ScannerVideoUpload(id=uuid.uuid4(), account_id=s.account_id, session_id=s.id,
                           filename=name, mime_type=EXTENSIONS[ext], size_bytes=size_bytes,
                           part_bytes=part, parts_total=math.ceil(size_bytes / part),
                           parts_received=[], status="uploading")
    db.add(v)
    db.flush()
    return v


def get(db: Session, video_id: uuid.UUID, *, lock: bool = False) -> ScannerVideoUpload:
    q = select(ScannerVideoUpload).where(ScannerVideoUpload.id == video_id)
    v = db.scalar(q.with_for_update() if lock else q)       # RLS: own uploads only
    if v is None:
        raise NotFound("Video not found", code="video_not_found")
    return v


def put_part(db: Session, v: ScannerVideoUpload, n: int, data: bytes) -> ScannerVideoUpload:
    if v.status != "uploading":
        raise Conflict("This video is no longer being uploaded", code="video_not_uploading")
    if not 1 <= n <= v.parts_total:
        raise VideoRejected("No such part", code="invalid_part")
    expected = v.part_bytes if n < v.parts_total else v.size_bytes - v.part_bytes * (n - 1)
    if len(data) != expected:
        raise VideoRejected(f"Part {n} must be {expected} bytes", code="invalid_part_size")
    if n == 1 and not _sniff(data[:16]):
        raise VideoRejected("Not an MP4, MOV or WebM video", code="unsupported_video")
    try:
        get_storage().put(_key(v, n), data, "application/octet-stream")
    except StorageError as e:
        raise StorageUnavailable("File storage is unavailable; the upload will resume") from e
    v = get(db, v.id, lock=True)            # concurrent parts: re-read under lock
    if n not in v.parts_received:
        v.parts_received = sorted([*v.parts_received, n])
    v.updated_at = datetime.now(UTC)
    return v


def complete(db: Session, v: ScannerVideoUpload, s: ScannerCollectionSession) -> None:
    require_open(s)
    if v.status != "uploading":
        raise Conflict("This video was already sent", code="video_not_uploading")
    missing = sorted(set(range(1, v.parts_total + 1)) - set(v.parts_received))
    if missing:
        raise Conflict(f"{len(missing)} part(s) missing", code="video_parts_missing")
    v.status, v.updated_at = "queued", datetime.now(UTC)
    if s.status == "draft":
        s.status = "collecting"
    s.updated_at = v.updated_at
    queue.enqueue(db, JOB_KIND, {"account_id": str(v.account_id), "video_id": str(v.id)},
                  max_attempts=2)


def cancel(db: Session, v: ScannerVideoUpload) -> list[str]:
    """Forget an upload (not while it is being cut). Returns the part keys to delete."""
    if v.status in ("queued", "processing"):
        raise Conflict("This video is being cut into images", code="video_processing")
    keys = [_key(v, n) for n in range(1, v.parts_total + 1)]
    db.delete(v)
    return keys


def delete_parts(keys: list[str]) -> None:
    storage = get_storage()
    for k in keys:
        try:
            storage.delete(k)
        except StorageError:
            log.warning("scanner_video_part_delete_failed")


def part_keys(v: ScannerVideoUpload) -> list[str]:
    return [_key(v, n) for n in range(1, v.parts_total + 1)]


# ---- cutting (worker) ----------------------------------------------------------------------
def _limits(memory_mb: int, cpu_seconds: int):  # noqa: ANN202
    def apply() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (memory_mb * 2**20, memory_mb * 2**20))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return apply


def cut_file(path: Path, out: Path) -> dict:
    """Run the cutting in a child process with limits; its JSON answer, or an error."""
    cfg = get_settings()
    root = Path(__file__).resolve().parents[2]          # the backend folder (holds `app`)
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(root),
           "HOME": str(out), "OMP_NUM_THREADS": "2"}
    try:
        p = subprocess.run(   # noqa: S603 — fixed interpreter and module, paths we created
            [sys.executable, "-m", "app.scanner.video_cut", str(path), str(out),
             str(cfg.scanner_video_max_seconds), str(cfg.scanner_video_max_frames),
             str(cfg.scanner_video_sample_fps)],
            cwd=root, env=env, capture_output=True,
            timeout=cfg.scanner_video_decode_timeout_seconds,
            preexec_fn=_limits(cfg.scanner_video_decode_memory_mb,
                               cfg.scanner_video_decode_timeout_seconds))
    except subprocess.TimeoutExpired:
        return {"error": "video_timeout"}
    if p.returncode != 0:
        log.warning("scanner_video_cut_failed", extra={"code": p.returncode,
                                                         "stderr": p.stderr[-2000:].decode(
                                                             "utf-8", "replace")})
        return {"error": "corrupt_video" if p.returncode > 0 else "video_too_large"}
    try:
        return json.loads(p.stdout or b"{}")
    except ValueError:
        return {"error": "corrupt_video"}


def start_time(filename: str, creation_time: str | None, uploaded: datetime,
               duration: float | None) -> datetime:
    """When the recording started: from the file name (phone recordings are named with the
    date), else the video's creation time, else upload time minus the duration."""
    tz = get_settings().scanner_extraction_timezone
    t = dates.captured_at(filename, uploaded, tz)
    if t != uploaded:
        return t
    if creation_time:
        try:
            c = datetime.fromisoformat(creation_time.replace("Z", "+00:00"))
            c = c if c.tzinfo else c.replace(tzinfo=UTC)
            if uploaded - timedelta(days=366) <= c <= uploaded + timedelta(minutes=5) \
                    and c.year > 2001:                # 1904/1970 = no real date
                return c.astimezone(UTC)
        except ValueError:
            pass
    return uploaded - timedelta(seconds=duration or 0)


def frame_name(start: datetime, t: float) -> str:
    """`capture-video-0m42s-20261222-101542.jpg`: time in the video, then the capture time
    in UTC (read back by `dates.captured_at`)."""
    at = (start + timedelta(seconds=t)).astimezone(UTC)
    return f"capture-video-{int(t) // 60}m{int(t) % 60:02d}s-{at:%Y%m%d-%H%M%S}.jpg"


def _finish(db: Session, v: ScannerVideoUpload, status: str, error: str | None = None,
            **fields) -> None:  # noqa: ANN003
    v.status, v.error_code, v.updated_at = status, error, datetime.now(UTC)
    for k, val in fields.items():
        setattr(v, k, val)


def run(db: Session, account_id: uuid.UUID, video_id: uuid.UUID) -> str:
    from app.scanner import uploads

    set_scanner_context(db, account_id=account_id)
    v = db.get(ScannerVideoUpload, video_id)
    if v is None or v.status not in ("queued", "processing"):
        return "skipped"
    s = db.get(ScannerCollectionSession, v.session_id)
    keys = part_keys(v)
    if s is None or s.status not in OPEN_STATUSES:
        _finish(db, v, "failed", "session_not_open")
        db.commit()
        delete_parts(keys)
        return "failed"
    _finish(db, v, "processing")
    info = (v.filename, v.size_bytes, v.created_at)
    db.commit()                              # the agent sees "processing" while it is cut

    work = Path(tempfile.mkdtemp(prefix="scanner-video-"))
    try:
        src = work / "video"
        storage = get_storage()
        with open(src, "wb") as f:
            for k in keys:
                f.write(storage.get(k))
        if src.stat().st_size != info[1]:
            res = {"error": "corrupt_video"}
        else:
            (work / "frames").mkdir()
            res = cut_file(src, work / "frames")
        src.unlink(missing_ok=True)

        set_scanner_context(db, account_id=account_id)
        v = db.get(ScannerVideoUpload, video_id)
        s = db.get(ScannerCollectionSession, v.session_id) if v else None
        if v is None or s is None:
            return "skipped"
        if "error" in res:
            _finish(db, v, "failed", res["error"], duration_seconds=res.get("duration"))
            db.commit()
            delete_parts(keys)
            return "failed"
        if s.status not in OPEN_STATUSES:
            _finish(db, v, "failed", "session_not_open")
            db.commit()
            delete_parts(keys)
            return "failed"
        begin = start_time(info[0], res.get("creation_time"), info[2], res.get("duration"))
        files = [(frame_name(begin, fr["t"]), (work / "frames" / fr["file"]).read_bytes())
                 for fr in res["frames"]]
        added = 0
        for i in range(0, len(files), ADD_BATCH):
            results = uploads.add_screenshots(db, s, files[i:i + ADD_BATCH])
            added += sum(r.status == "added" for r in results)
        _finish(db, v, "done", None if added else "no_new_frames", frames_added=added,
                frames_truncated=bool(res.get("truncated")),
                duration_seconds=res.get("duration"))
        from app.scanner.audit import record
        record(db, account_id=account_id, action="video.cut", target_type="collection_session",
               target_id=s.id, meta={"frames": added, "truncated": bool(res.get("truncated"))})
        db.commit()
        delete_parts(keys)
        return "done"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def fail(account_id: uuid.UUID, video_id: uuid.UUID) -> None:
    """Last attempt failed with an unexpected error: show it to the agent, drop the parts."""
    with session_scope() as db:
        set_scanner_context(db, account_id=account_id)
        v = db.get(ScannerVideoUpload, video_id)
        if v is not None and v.status in ("queued", "processing"):
            _finish(db, v, "failed", "video_failed")
            keys = part_keys(v)
        else:
            return
    delete_parts(keys)


def cleanup(now: datetime | None = None) -> int:
    """Daily: delete the parts of uploads unfinished or failed for more than STALE_HOURS."""
    with session_scope() as db:
        rows = db.execute(text("SELECT * FROM scanner_stale_video_uploads(:h)"),
                          {"h": STALE_HOURS}).all()
    n = 0
    for row in rows:
        try:
            with session_scope() as db:
                set_scanner_context(db, account_id=row.account_id)
                v = db.get(ScannerVideoUpload, row.id)
                if v is None:
                    continue
                keys = part_keys(v)
                _finish(db, v, "expired", v.error_code or "upload_abandoned")
            delete_parts(keys)
            n += 1
        except Exception:
            log.exception("scanner_video_cleanup_failed", extra={"video_id": str(row.id)})
    return n
