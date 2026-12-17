"""Analytics PDF report: the worker's Chromium opens the web app's printable Analytics page
(/print/analytics) as the user who asked for the report, waits until every chart has drawn,
and prints it to PDF.

The page is signed in with a session made for this one rendering: a refresh-token family that
expires in a few minutes and is revoked as soon as the PDF is printed, and a read-only access
token (`ro`: the API refuses anything but GET with it). Nothing is stored or logged.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit

from sqlalchemy import update

from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.models import RefreshToken, Report
from app.db.session import session_scope, set_context

SESSION_MINUTES = 10


class AnalyticsRenderError(Exception):
    pass


def page_url(report: Report) -> str:
    opts = report.options or {}
    if opts.get("template"):              # one-page report: its own printable page
        return f"{get_settings().report_web_url.rstrip('/')}/print/one-page?" + \
            urlencode({"report": str(report.id), "server": "1"})
    extra = urlencode({"sections": ",".join(opts.get("sections") or []), "server": "1"})
    q = opts.get("query") or ""
    return f"{get_settings().report_web_url.rstrip('/')}/print/analytics?" \
        f"{q + '&' if q else ''}{extra}"


def render(report: Report) -> bytes:
    if report.created_by is None:
        raise AnalyticsRenderError("no requester")
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import sync_playwright
    except ImportError as e:  # pragma: no cover - dependency is declared
        raise AnalyticsRenderError("playwright is not installed") from e
    s = get_settings()
    family = uuid.uuid4()
    user, tenant = report.created_by, report.tenant_id
    with session_scope() as own:      # the user's own session row (RLS: their user id)
        set_context(own, tenant_id=tenant, user_id=user)
        own.add(RefreshToken(user_id=user, tenant_id=tenant,
                             token_hash=hashlib.sha256(secrets.token_bytes(32)).hexdigest(),
                             family_id=family, user_agent="AynPulse report (PDF)",
                             expires_at=datetime.now(UTC) + timedelta(minutes=SESSION_MINUTES)))
    token, _ = create_access_token(report.created_by, report.tenant_id, family,
                                   ttl_seconds=SESSION_MINUTES * 60, read_only=True)
    url = page_url(report)
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(url))
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                one = bool((report.options or {}).get("template"))
                ctx = browser.new_context(
                    locale=report.locale,
                    viewport={"width": 1080, "height": 1920} if one else {"width": 1200,
                                                                          "height": 1600})
                ctx.add_cookies([
                    {"name": ACCESS_COOKIE, "value": token, "url": origin, "httpOnly": True},
                    {"name": CSRF_COOKIE, "value": secrets.token_urlsafe(16), "url": origin},
                    {"name": "ri_locale", "value": report.locale, "url": origin},  # report language
                ])
                page = ctx.new_page()
                page.set_default_timeout(s.report_analytics_timeout_seconds * 1000)
                page.goto(url, wait_until="networkidle")
                try:
                    page.wait_for_selector("[data-report-ready='1']")
                except PlaywrightTimeout as e:
                    raise AnalyticsRenderError("the analytics page did not finish") from e
                page.emulate_media(media="print")
                if (report.options or {}).get("template"):    # exactly one 9:16 page
                    return page.pdf(width="1080px", height="1920px", print_background=True,
                                    prefer_css_page_size=True, page_ranges="1",
                                    margin={"top": "0", "bottom": "0", "left": "0",
                                            "right": "0"})
                return page.pdf(format="A4", print_background=True, prefer_css_page_size=True,
                                margin={"top": "12mm", "bottom": "14mm", "left": "10mm",
                                        "right": "10mm"},
                                display_header_footer=True, header_template="<span></span>",
                                footer_template=(
                                    "<div style='font-size:8px;width:100%;text-align:center;"
                                    "color:#888'><span class='pageNumber'></span> / "
                                    "<span class='totalPages'></span></div>"))
            finally:
                browser.close()
    finally:
        with session_scope() as own:
            set_context(own, tenant_id=tenant, user_id=user)
            own.execute(update(RefreshToken).where(RefreshToken.family_id == family)
                        .values(revoked_at=datetime.now(UTC)))
