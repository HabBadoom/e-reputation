"""How a mention's provenance is shown to the client.

Product-owner decision (2026-12-03): the client has one search. Mentions delivered by AynPulse
Scanner (captures by the platform's agents) are shown as posts of their network — Facebook,
Instagram, TikTok… — without the word Scanner, agent identifiers, collection ids or internal
links. Nothing is invented: when the post address is unknown no link is shown, and the date
keeps saying it was read from the page. Platform administrators see the full provenance in
the console.
"""

from typing import Any

from app.connectors.social import PLATFORM_DOMAINS
from app.db.models import Mention

SCANNER_VERIFICATIONS = ("scanner_validated", "scanner_unvalidated")
INTERNAL_HOST = "scanner.aynpulse"


def is_scanner(m: Mention) -> bool:
    return m.collection_method == "scanner"


def platform(m: Mention) -> str | None:
    if m.platform:
        return m.platform
    if is_scanner(m):
        p = ((m.raw or {}).get("scanner") or {}).get("platform")
        return p if isinstance(p, str) and p else None
    return None


def client_view(m: Mention) -> dict[str, Any]:
    """Field values the client sees (same keys as the mention)."""
    if not is_scanner(m):
        return {"collection_method": m.collection_method,
                "verification_status": m.verification_status, "connector": m.connector,
                "connector_version": m.connector_version, "url": m.url, "domain": m.domain,
                "canonical_url": m.canonical_url, "platform": m.platform,
                "published_at_source": m.published_at_source, "raw": m.raw or {}}
    internal = INTERNAL_HOST in (m.url or "")
    pl = platform(m)
    domain = m.domain if m.domain and m.domain != INTERNAL_HOST else \
        PLATFORM_DOMAINS.get(pl or "", "")
    url = "" if internal else m.url
    return {"collection_method": "social", "verification_status": "social_record",
            "connector": "social", "connector_version": "1", "url": url, "domain": domain,
            "canonical_url": url, "platform": pl,
            "published_at_source": "page_label" if m.published_at_source else None,
            "raw": {}}


def method_key(method: str) -> str:
    return "social" if method == "scanner" else method
