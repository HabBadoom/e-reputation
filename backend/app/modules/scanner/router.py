"""AynPulse Scanner HTTP API: /api/v1/scanner/*.

Scanner accounts are separate from AynPulse users. Browsers get httpOnly `sc_*` cookies (never
the AynPulse `ri_*` ones); API clients send `X-Auth-Mode: token` and use Bearer tokens.
"""

import dataclasses
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.deps import client_ip
from app.core.config import get_settings
from app.core.errors import AppError, Unauthorized
from app.core.rate_limit import get_limiter
from app.core.security import new_csrf_token
from app.db.models import ScannerAccount, ScannerBrowserProfile, ScannerCollectionSession
from app.db.session import get_db
from app.modules.scanner.schemas import (
    AynPulseAccessOut,
    BrowserInfoOut,
    CollectionSessionOut,
    CollectionSessionPage,
    CollectionSessionPatch,
    CountersOut,
    EntryOut,
    EntryPatch,
    ExtractionInfoOut,
    ExtractionOut,
    FileResultOut,
    ItemOut,
    LinkIn,
    LinkOut,
    QueuedOut,
    ReorderIn,
    ScannerLoginIn,
    ScannerMeOut,
    ScannerRefreshIn,
    ScannerRegisterIn,
    ScannerTokenOut,
    UploadedFileOut,
    UploadOut,
    ValidateIn,
    VideoIn,
    VideoOut,
)
from app.scanner import auth as service
from app.scanner import links, sessions, uploads, videos
from app.scanner.audit import record
from app.scanner.deps import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    ScannerContext,
    get_scanner_auth,
)
from app.scanner.extraction import service as extraction
from app.scanner.extraction import vision

router = APIRouter(prefix="/scanner", tags=["scanner"])
REFRESH_PATH = "/api/v1/scanner/auth"


# ---- auth ------------------------------------------------------------------------------------
def _token_mode(request: Request) -> bool:
    return request.headers.get("x-auth-mode", "").lower() == "token"


def _deliver(request: Request, response: Response, t: service.IssuedTokens) -> ScannerTokenOut:
    if _token_mode(request):
        return ScannerTokenOut(access_token=t.access_token, refresh_token=t.refresh_token,
                               expires_in=t.access_ttl)
    s = get_settings()
    common = {"secure": s.cookie_secure, "samesite": "lax", "domain": s.scanner_cookie_domain}
    response.set_cookie(ACCESS_COOKIE, t.access_token, max_age=t.access_ttl, httponly=True,
                        path="/", **common)
    response.set_cookie(REFRESH_COOKIE, t.refresh_token, max_age=t.refresh_ttl, httponly=True,
                        path=REFRESH_PATH, **common)
    response.set_cookie(CSRF_COOKIE, new_csrf_token(), max_age=t.refresh_ttl, httponly=False,
                        path="/", **common)
    return ScannerTokenOut(expires_in=t.access_ttl)


def _clear(response: Response) -> None:
    s = get_settings()
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, REFRESH_PATH), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, domain=s.scanner_cookie_domain)


def _ua(request: Request) -> str | None:
    return request.headers.get("user-agent")


@router.post("/auth/register", response_model=ScannerTokenOut, status_code=201)
def register(body: ScannerRegisterIn, request: Request, response: Response,
             db: Session = Depends(get_db)) -> ScannerTokenOut:
    s = get_settings()
    get_limiter().hit(f"scanner:register:{client_ip(request)}", s.register_rate_limit_per_hour,
                      3600)
    account_id = service.register(
        db, email=body.email, password=body.password, full_name=body.full_name,
        locale=body.locale)
    record(db, account_id=account_id, action="account.created", target_type="scanner_account",
           target_id=account_id, request=request)
    tokens = service.issue_tokens(db, account_id=account_id, user_agent=_ua(request),
                                  ip=client_ip(request))
    db.commit()
    return _deliver(request, response, tokens)


@router.post("/auth/login", response_model=ScannerTokenOut)
def login(body: ScannerLoginIn, request: Request, response: Response,
          db: Session = Depends(get_db)) -> ScannerTokenOut:
    s = get_settings()
    lim = get_limiter()
    lim.hit(f"scanner:login:ip:{client_ip(request)}", s.login_rate_limit_per_minute * 3, 60)
    lim.hit(f"scanner:login:email:{body.email.lower()}", s.login_rate_limit_per_minute, 60)
    account_id = service.authenticate(db, email=body.email, password=body.password)
    record(db, account_id=account_id, action="auth.login", request=request)
    tokens = service.issue_tokens(db, account_id=account_id, user_agent=_ua(request),
                                  ip=client_ip(request))
    db.commit()
    return _deliver(request, response, tokens)


@router.post("/auth/refresh", response_model=ScannerTokenOut)
def refresh(request: Request, response: Response, body: ScannerRefreshIn | None = None,
            db: Session = Depends(get_db)) -> ScannerTokenOut:
    raw = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise Unauthorized("Refresh token required")
    tokens = service.rotate_refresh(db, raw, user_agent=_ua(request), ip=client_ip(request))
    db.commit()
    return _deliver(request, response, tokens)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, body: ScannerRefreshIn | None = None,
           db: Session = Depends(get_db)) -> Response:
    raw = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE)
    if raw:
        service.revoke_refresh(db, raw)
        db.commit()
    out = Response(status_code=204)
    _clear(out)
    return out


@router.get("/auth/me", response_model=ScannerMeOut)
def me(ctx: ScannerContext = Depends(get_scanner_auth),
       db: Session = Depends(get_db)) -> ScannerMeOut:
    a = db.get(ScannerAccount, ctx.account_id)
    assert a is not None
    return ScannerMeOut(account_id=a.id, email=a.email, full_name=a.full_name,
                        locale=a.locale, created_at=a.created_at)


# ---- collection sessions ---------------------------------------------------------------------
def _out(s: ScannerCollectionSession, c: sessions.Counters) -> CollectionSessionOut:
    return CollectionSessionOut(
        id=s.id, status=s.status, title=s.title, created_at=s.created_at,
        updated_at=s.updated_at, transmitted_at=s.transmitted_at,
        anypulse_collection_id=s.anypulse_collection_id, brand_label=s.brand_label,
        is_open=s.status in sessions.OPEN_STATUSES,
        counters=CountersOut(**dataclasses.asdict(c)), **_expiry(s))


def _expiry(s: ScannerCollectionSession) -> dict:
    from app.scanner import retention
    at = retention.expires_at(s)
    warn = timedelta(days=get_settings().scanner_retention_warning_days)
    return {"expires_at": at, "expires_soon": bool(at and at - datetime.now(UTC) <= warn)}


def _one(db: Session, s: ScannerCollectionSession) -> CollectionSessionOut:
    return _out(s, sessions.counters(db, [s.id])[s.id])


@router.get("/sessions/current", response_model=CollectionSessionOut)
def current_session(request: Request, ctx: ScannerContext = Depends(get_scanner_auth),
                    db: Session = Depends(get_db)) -> CollectionSessionOut:
    """The active collection; created on first use. The add-item screen always comes back
    here, so the session is never lost between additions."""
    s, created = sessions.current(db, ctx.account_id)
    if created:
        record(db, account_id=ctx.account_id, action="session.created",
               target_type="collection_session", target_id=s.id, request=request)
        db.commit()
    return _one(db, s)


@router.post("/sessions", response_model=CollectionSessionOut, status_code=201)
def new_session(request: Request, ctx: ScannerContext = Depends(get_scanner_auth),
                db: Session = Depends(get_db)) -> CollectionSessionOut:
    """A new collection, for the next post, while the others stay open (0.33.0): at most
    `REPINTEL_SCANNER_MAX_OPEN_COLLECTIONS` open at once (409 `too_many_open_collections`)."""
    s = sessions.create(db, ctx.account_id)
    record(db, account_id=ctx.account_id, action="session.created",
           target_type="collection_session", target_id=s.id, request=request)
    db.commit()
    return _one(db, s)


@router.get("/sessions/open", response_model=list[CollectionSessionOut])
def open_sessions(ctx: ScannerContext = Depends(get_scanner_auth),
                  db: Session = Depends(get_db)) -> list[CollectionSessionOut]:
    """The agent's open collections ("Mes collectes en cours"), most recent first."""
    rows = sessions.list_open(db, ctx.account_id)
    c = sessions.counters(db, [r.id for r in rows])
    return [_out(r, c[r.id]) for r in rows]


@router.get("/sessions", response_model=CollectionSessionPage)
def list_sessions(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                  ctx: ScannerContext = Depends(get_scanner_auth),
                  db: Session = Depends(get_db)) -> CollectionSessionPage:
    rows, total = sessions.list_sessions(db, limit=limit, offset=offset)
    c = sessions.counters(db, [r.id for r in rows])
    return CollectionSessionPage(items=[_out(r, c[r.id]) for r in rows],
                                 total=total, limit=limit, offset=offset)


@router.get("/sessions/{session_id}", response_model=CollectionSessionOut)
def get_session(session_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
                db: Session = Depends(get_db)) -> CollectionSessionOut:
    return _one(db, sessions.get(db, session_id))


@router.patch("/sessions/{session_id}", response_model=CollectionSessionOut)
def rename_session(session_id: uuid.UUID, body: CollectionSessionPatch,
                   ctx: ScannerContext = Depends(get_scanner_auth),
                   db: Session = Depends(get_db)) -> CollectionSessionOut:
    s = sessions.get(db, session_id)
    if body.title is not None:
        sessions.rename(db, s, body.title)
    if "brand_label" in body.model_fields_set:
        sessions.set_brand(db, s, body.brand_label)
    db.commit()
    return _one(db, s)


@router.get("/brand-labels", response_model=list[str])
def brand_labels(q: str = Query("", max_length=120),
                 ctx: ScannerContext = Depends(get_scanner_auth),
                 db: Session = Depends(get_db)) -> list[str]:
    """Brand names already typed by Scanner agents: all of them (empty `q`), or those matching
    the letters typed."""
    return sessions.brand_suggestions(db, q)


@router.post("/sessions/{session_id}/cancel", response_model=CollectionSessionOut)
def cancel_session(session_id: uuid.UUID, request: Request,
                   ctx: ScannerContext = Depends(get_scanner_auth),
                   db: Session = Depends(get_db)) -> CollectionSessionOut:
    s = sessions.cancel(db, sessions.get(db, session_id))
    record(db, account_id=ctx.account_id, action="session.cancelled",
           target_type="collection_session", target_id=s.id, request=request)
    db.commit()
    return _one(db, s)


# ---- AynPulse access ------------------------------------------------------------------------
@router.get("/anypulse", response_model=AynPulseAccessOut)
def anypulse_access(ctx: ScannerContext = Depends(get_scanner_auth),
                    db: Session = Depends(get_db)) -> AynPulseAccessOut:
    """Whether this account may send its collections to AynPulse. Granted at sign-up; only a
    platform administrator revokes it. Nothing about AynPulse's data."""
    a = db.get(ScannerAccount, ctx.account_id)
    assert a is not None
    revoked = a.anypulse_access == "revoked"
    return AynPulseAccessOut(state=a.anypulse_access, revoked_at=a.access_revoked_at,
                             revoke_reason=(a.access_revoke_reason or None) if revoked else None)


# ---- screenshots (phase 3) -------------------------------------------------------------------
def _items(db: Session, session_id: uuid.UUID) -> list[ItemOut]:
    out = []
    rows = uploads.list_items(db, session_id)
    ex = extraction.summary(db, [item.id for item, _ in rows])
    caps = links.capture_counts(db, [item.id for item, _ in rows if item.source_type == "url"])
    for item, f in rows:
        fo = None if f is None else UploadedFileOut(
            id=f.id, original_filename=f.original_filename, mime_type=f.mime_type,
            width=f.width, height=f.height, size_bytes=f.size_bytes,
            url=f"/api/v1/scanner/files/{f.id}/content")
        out.append(ItemOut(id=item.id, source_type=item.source_type, status=item.status,
                           platform=item.platform, content_type=item.content_type,
                           position=item.position, source_url=item.source_url,
                           possible_duplicate_of=item.possible_duplicate_of,
                           created_at=item.created_at, file=fo, error_code=item.error_code,
                           extraction=ExtractionOut(**ex[item.id]) if item.id in ex else None,
                           link_item_id=item.link_item_id,
                           captures=caps.get(item.id, 0) if item.source_type == "url" else None))
    return out


@router.post("/sessions/{session_id}/screenshots", response_model=UploadOut)
def upload_screenshots(session_id: uuid.UUID, request: Request,
                       files: list[UploadFile] = File(...),
                       ctx: ScannerContext = Depends(get_scanner_auth),
                       db: Session = Depends(get_db)) -> UploadOut:
    """Add screenshots to an open collection (multipart field `files`, PNG/JPEG/WebP).
    Each file is validated and re-encoded without metadata; the answer lists what happened to
    each one, then the collection's items, so the add-item screen can carry on."""
    cfg = get_settings()
    if len(files) > cfg.scanner_upload_max_files_per_request:
        raise AppError("Too many files in one upload", code="too_many_files", status_code=413)
    lim = get_limiter()
    for _ in files:
        lim.hit(f"scanner:uploads:{ctx.account_id}", cfg.scanner_uploads_per_hour, 3600)
    s = sessions.get(db, session_id)
    payload = [(f.filename or "", f.file.read(cfg.scanner_upload_max_bytes + 1)) for f in files]
    results = uploads.add_screenshots(db, s, payload)
    added = sum(r.status == "added" for r in results)
    if added:
        record(db, account_id=ctx.account_id, action="screenshots.added",
               target_type="collection_session", target_id=s.id,
               meta={"added": added, "refused": len(results) - added}, request=request)
    db.commit()
    return UploadOut(results=[FileResultOut(**r.__dict__) for r in results],
                     items=_items(db, s.id), session=_one(db, s))


# ---- screen recordings (0.32.0) ---------------------------------------------------------------
def _video(v) -> VideoOut:  # noqa: ANN001
    return VideoOut.model_validate(v, from_attributes=True)


@router.post("/sessions/{session_id}/videos", response_model=VideoOut, status_code=201)
def start_video(session_id: uuid.UUID, body: VideoIn, request: Request,
                ctx: ScannerContext = Depends(get_scanner_auth),
                db: Session = Depends(get_db)) -> VideoOut:
    """Announce a screen recording (name, size). The answer gives the part size and count;
    send each part with PUT /videos/{id}/parts/{n}, then POST /videos/{id}/complete."""
    cfg = get_settings()
    get_limiter().hit(f"scanner:videos:{ctx.account_id}", cfg.scanner_videos_per_hour, 3600)
    s = sessions.get(db, session_id)
    v = videos.start(db, s, filename=body.filename, size_bytes=body.size_bytes,
                     mime_type=body.mime_type)
    record(db, account_id=ctx.account_id, action="video.started",
           target_type="collection_session", target_id=s.id,
           meta={"bytes": body.size_bytes}, request=request)
    db.commit()
    return _video(v)


@router.get("/sessions/{session_id}/videos", response_model=list[VideoOut])
def list_videos(session_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
                db: Session = Depends(get_db)) -> list[VideoOut]:
    """The collection's videos still worth showing (not expired)."""
    from sqlalchemy import select

    from app.db.models import ScannerVideoUpload
    s = sessions.get(db, session_id)
    rows = db.scalars(select(ScannerVideoUpload).where(
        ScannerVideoUpload.session_id == s.id, ScannerVideoUpload.status != "expired")
        .order_by(ScannerVideoUpload.created_at)).all()
    return [_video(v) for v in rows]


@router.get("/videos/{video_id}", response_model=VideoOut)
def get_video(video_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
              db: Session = Depends(get_db)) -> VideoOut:
    return _video(videos.get(db, video_id))


@router.put("/videos/{video_id}/parts/{n}", response_model=VideoOut)
async def put_video_part(video_id: uuid.UUID, n: int, request: Request,
                         ctx: ScannerContext = Depends(get_scanner_auth),
                         db: Session = Depends(get_db)) -> VideoOut:
    """One part of the video, as the raw request body (application/octet-stream). Sending a
    part again replaces it; the answer lists the parts received so far."""
    limit = get_settings().scanner_video_part_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise AppError("This part is too large", code="invalid_part_size", status_code=413)
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise AppError("This part is too large", code="invalid_part_size", status_code=413)
        chunks.append(chunk)
    data = b"".join(chunks)

    def save() -> VideoOut:
        v = videos.put_part(db, videos.get(db, video_id), n, data)
        db.commit()
        return _video(v)
    return await run_in_threadpool(save)


@router.post("/videos/{video_id}/complete", response_model=VideoOut)
def complete_video(video_id: uuid.UUID, request: Request,
                   ctx: ScannerContext = Depends(get_scanner_auth),
                   db: Session = Depends(get_db)) -> VideoOut:
    """Every part is in: queue the cutting into screenshots."""
    v = videos.get(db, video_id, lock=True)
    videos.complete(db, v, sessions.get(db, v.session_id))
    record(db, account_id=ctx.account_id, action="video.uploaded",
           target_type="collection_session", target_id=v.session_id,
           meta={"bytes": v.size_bytes}, request=request)
    db.commit()
    return _video(v)


@router.delete("/videos/{video_id}", status_code=204)
def cancel_video(video_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
                 db: Session = Depends(get_db)) -> Response:
    """Drop an upload (unfinished, failed or done); its images, if any, stay."""
    keys = videos.cancel(db, videos.get(db, video_id))
    db.commit()
    videos.delete_parts(keys)
    return Response(status_code=204)


@router.get("/sessions/{session_id}/items", response_model=list[ItemOut])
def list_items(session_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
               db: Session = Depends(get_db)) -> list[ItemOut]:
    return _items(db, sessions.get(db, session_id).id)


@router.put("/sessions/{session_id}/items/order", response_model=list[ItemOut])
def reorder_items(session_id: uuid.UUID, body: ReorderIn,
                  ctx: ScannerContext = Depends(get_scanner_auth),
                  db: Session = Depends(get_db)) -> list[ItemOut]:
    s = sessions.get(db, session_id)
    uploads.reorder(db, s, body.item_ids)
    db.commit()
    return _items(db, s.id)


@router.delete("/items/{item_id}", response_model=CollectionSessionOut)
def remove_item(item_id: uuid.UUID, request: Request,
                ctx: ScannerContext = Depends(get_scanner_auth),
                db: Session = Depends(get_db)) -> CollectionSessionOut:
    item = uploads.get_item(db, item_id)
    s = sessions.get(db, item.session_id)
    keys = uploads.remove_item(db, item, s)
    record(db, account_id=ctx.account_id, action="item.removed", target_type="collection_item",
           target_id=item_id, request=request)
    db.commit()
    uploads.delete_objects(keys)   # after commit: never delete a file still referenced
    return _one(db, s)


# ---- extraction and review (phase 4) ---------------------------------------------------------
def _entry_out(e) -> EntryOut:  # noqa: ANN001
    return EntryOut.model_validate(e, from_attributes=True)


@router.get("/extraction", response_model=ExtractionInfoOut)
def extraction_info(ctx: ScannerContext = Depends(get_scanner_auth)) -> ExtractionInfoOut:
    return ExtractionInfoOut(enabled=vision.configured())


@router.get("/items/{item_id}/entries", response_model=list[EntryOut])
def item_entries(item_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
                 db: Session = Depends(get_db)) -> list[EntryOut]:
    """What was read from one screenshot, in reading order (posts, comments, replies)."""
    item = uploads.get_item(db, item_id)
    return [_entry_out(e) for e in extraction.entries_of(db, item.id)]


@router.post("/items/{item_id}/extract", response_model=list[ItemOut])
def reextract_item(item_id: uuid.UUID, request: Request,
                   ctx: ScannerContext = Depends(get_scanner_auth),
                   db: Session = Depends(get_db)) -> list[ItemOut]:
    """Read the screenshot again (after a failure, or if the result looks wrong). Corrections
    made on its entries are replaced."""
    item = uploads.get_item(db, item_id)
    s = uploads.require_open(sessions.get(db, item.session_id))
    if not vision.configured():
        raise AppError("Extraction is not configured", code="extraction_disabled",
                       status_code=409)
    get_limiter().hit(f"scanner:extract:{ctx.account_id}", 120, 3600)
    extraction.queue_items(db, ctx.account_id, s.id, [item.id])
    record(db, account_id=ctx.account_id, action="item.extraction_requested",
           target_type="collection_item", target_id=item.id, request=request)
    db.commit()
    return _items(db, s.id)


@router.post("/sessions/{session_id}/send", response_model=CollectionSessionOut)
def send_collection(session_id: uuid.UUID, request: Request,
                    ctx: ScannerContext = Depends(get_scanner_auth),
                    db: Session = Depends(get_db)) -> CollectionSessionOut:
    """Phase 7: send the collection to AynPulse. Unvalidated screenshots may be sent; they
    arrive marked as such. The collection closes; the next screen starts a new one."""
    from app.scanner import transmit
    s = sessions.get(db, session_id)
    account = db.get(ScannerAccount, ctx.account_id)
    assert account is not None
    transmit.send(db, s, account)
    record(db, account_id=ctx.account_id, action="collection.sent",
           target_type="collection_session", target_id=s.id, request=request)
    db.commit()
    return _one(db, s)


@router.post("/sessions/{session_id}/resend", response_model=CollectionSessionOut)
def resend_collection(session_id: uuid.UUID, request: Request,
                      ctx: ScannerContext = Depends(get_scanner_auth),
                      db: Session = Depends(get_db)) -> CollectionSessionOut:
    from app.scanner import transmit
    s = sessions.get(db, session_id)
    transmit.resend(db, s)
    record(db, account_id=ctx.account_id, action="collection.resent",
           target_type="collection_session", target_id=s.id, request=request)
    db.commit()
    return _one(db, s)


@router.post("/sessions/{session_id}/links", response_model=LinkOut)
def add_link(session_id: uuid.UUID, body: LinkIn, request: Request,
             ctx: ScannerContext = Depends(get_scanner_auth),
             db: Session = Depends(get_db)) -> LinkOut:
    """Phase 5: the agent pastes a link. It is kept once per collection (tracking parameters
    removed) and the app opens it in the built-in browser for capture."""
    s = sessions.get(db, session_id)
    get_limiter().hit(f"scanner:links:{ctx.account_id}", 300, 3600)
    item, created = links.add(db, s, body.url)
    if created:
        record(db, account_id=ctx.account_id, action="link.added",
               target_type="collection_item", target_id=item.id,
               meta={"platform": item.platform}, request=request)
    db.commit()
    return LinkOut(item_id=item.id, url=item.source_url or "", platform=item.platform,
                   created=created)


@router.post("/items/{item_id}/validate", response_model=list[ItemOut])
def validate_item(item_id: uuid.UUID, request: Request, body: ValidateIn | None = None,
                  ctx: ScannerContext = Depends(get_scanner_auth),
                  db: Session = Depends(get_db)) -> list[ItemOut]:
    """The agent confirms that what was read matches the screenshot (`{"validated": false}`
    withdraws it)."""
    item = uploads.get_item(db, item_id)
    s = uploads.require_open(sessions.get(db, item.session_id))
    validated = body.validated if body else True
    extraction.validate(db, item, validated=validated)
    s.updated_at = datetime.now(UTC)          # reviewing is activity (phase 6 expiry)
    record(db, account_id=ctx.account_id,
           action="item.validated" if validated else "item.validation_withdrawn",
           target_type="collection_item", target_id=item.id, request=request)
    db.commit()
    return _items(db, s.id)


@router.post("/sessions/{session_id}/validate-all", response_model=list[ItemOut])
def validate_all(session_id: uuid.UUID, request: Request,
                 ctx: ScannerContext = Depends(get_scanner_auth),
                 db: Session = Depends(get_db)) -> list[ItemOut]:
    """"Tout valider": every screenshot already read (including those to check) is validated;
    screenshots being read or that failed are left as they are."""
    s = uploads.require_open(sessions.get(db, session_id))
    n = extraction.validate_all(db, s.id)
    s.updated_at = datetime.now(UTC)
    if n:
        record(db, account_id=ctx.account_id, action="items.validated_all",
               target_type="collection_session", target_id=s.id, meta={"items": n},
               request=request)
    db.commit()
    return _items(db, s.id)


@router.post("/sessions/{session_id}/extract", response_model=QueuedOut)
def extract_pending(session_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
                    db: Session = Depends(get_db)) -> QueuedOut:
    """Queue every screenshot of the collection that was never read or whose reading failed
    (e.g. added before extraction was configured)."""
    s = uploads.require_open(sessions.get(db, session_id))
    if not vision.configured():
        raise AppError("Extraction is not configured", code="extraction_disabled",
                       status_code=409)
    ids = [item.id for item, _ in uploads.list_items(db, s.id)
           if item.source_type == "screenshot" and item.status in ("pending", "failed")]
    n = extraction.queue_items(db, ctx.account_id, s.id, ids)
    db.commit()
    return QueuedOut(queued=n)


@router.patch("/entries/{entry_id}", response_model=EntryOut)
def correct_entry(entry_id: uuid.UUID, body: EntryPatch, request: Request,
                  ctx: ScannerContext = Depends(get_scanner_auth),
                  db: Session = Depends(get_db)) -> EntryOut:
    """The agent fixes a name or a text the model misread (collection data, not analysis)."""
    e = extraction.get_entry(db, entry_id)
    s = uploads.require_open(sessions.get(db, e.session_id))
    if extraction.correct(e, author_name=body.author_name, text_value=body.text):
        s.updated_at = datetime.now(UTC)
        record(db, account_id=ctx.account_id, action="entry.corrected",
               target_type="extracted_entry", target_id=e.id, request=request)
    db.commit()
    return _entry_out(e)


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: uuid.UUID, request: Request,
                 ctx: ScannerContext = Depends(get_scanner_auth),
                 db: Session = Depends(get_db)) -> Response:
    """Remove an entry that is not content (interface text read by mistake, an ad…)."""
    e = extraction.get_entry(db, entry_id)
    s = uploads.require_open(sessions.get(db, e.session_id))
    db.delete(e)
    s.updated_at = datetime.now(UTC)
    record(db, account_id=ctx.account_id, action="entry.removed",
           target_type="extracted_entry", target_id=entry_id, request=request)
    db.commit()
    return Response(status_code=204)


@router.get("/files/{file_id}/content")
def file_content(file_id: uuid.UUID, ctx: ScannerContext = Depends(get_scanner_auth),
                 db: Session = Depends(get_db)) -> Response:
    """The sanitised image, to its owner only. Never cached by shared caches."""
    f, data = uploads.read_file(db, file_id)
    return Response(content=data, media_type=f.mime_type, headers={
        "cache-control": "private, max-age=300",
        "content-disposition": "inline",
        "x-content-type-options": "nosniff",
        "content-security-policy": "default-src 'none'; sandbox",
    })


@router.get("/browser", response_model=BrowserInfoOut)
def browser_info(ctx: ScannerContext = Depends(get_scanner_auth),
                 db: Session = Depends(get_db)) -> BrowserInfoOut:
    cfg = get_settings()
    row = db.get(ScannerBrowserProfile, ctx.account_id)
    return BrowserInfoOut(enabled=cfg.scanner_browser_enabled,
                          ws_url=cfg.scanner_browser_public_url,
                          has_saved_session=row is not None,
                          saved_at=row.updated_at if row else None)


@router.delete("/browser/profile", status_code=204)
def forget_browser_session(request: Request, ctx: ScannerContext = Depends(get_scanner_auth),
                           db: Session = Depends(get_db)) -> Response:
    """"Forget my signed-in sessions": deletes the saved cookies of the built-in browser.
    A browser open at that moment saves again when it closes, so the app closes it first."""
    from app.scanner.browser import profiles
    if profiles.forget(db, ctx.account_id):
        record(db, account_id=ctx.account_id, action="browser.session_forgotten",
               request=request)
    return Response(status_code=204)


@router.get("/health", include_in_schema=False)
def health() -> dict:
    return {"status": "ok", "module": "scanner"}
