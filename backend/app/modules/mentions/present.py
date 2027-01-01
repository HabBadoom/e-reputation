"""How a mention's provenance is shown to the client.

Product-owner decisions (2026-12-03): the client has one search and sees nothing of how a
mention was collected. Social-network mentions — collected by AynPulse Scanner (the platform's
agents), by a third-party provider (Apify) or by a platform API (YouTube) — are all shown as
posts of their network (Facebook, Instagram, TikTok…): method `social`, verification
`social_record`, no provider, actor, run, agent or collection ids, no internal links. Web
mentions keep their generic method (web search, news, RSS) without the provider's name.
Nothing is invented: when the post address is unknown no link is shown. Platform
administrators see the full provenance in the console.
"""

from typing import Any

from app.collection.networks import network_of
from app.connectors.social import PLATFORM_DOMAINS
from app.db.models import Mention

SCANNER_VERIFICATIONS = ("scanner_validated", "scanner_unvalidated")
SOCIAL_METHODS = ("scanner", "third_party_provider", "platform_api")
SOCIAL_VERIFICATIONS = SCANNER_VERIFICATIONS + ("provider_record", "platform_api_record")
WEB_CONNECTORS = {"rss": "rss"}          # anything else collected from the web shows as "web"
INTERNAL_HOST = "scanner.aynpulse"


def is_scanner(m: Mention) -> bool:
    return m.collection_method == "scanner"


def is_social(m: Mention) -> bool:
    return m.collection_method in SOCIAL_METHODS


def platform(m: Mention) -> str | None:
    if m.platform:
        return m.platform
    if is_scanner(m):
        p = ((m.raw or {}).get("scanner") or {}).get("platform")
        return p if isinstance(p, str) and p else None
    return None


def client_view(m: Mention) -> dict[str, Any]:
    """Field values the client sees (same keys as the mention)."""
    if not is_social(m):
        return {"collection_method": m.collection_method,
                "verification_status": m.verification_status,
                "connector": WEB_CONNECTORS.get(m.connector, "web"), "connector_version": "",
                "url": m.url, "domain": m.domain, "canonical_url": m.canonical_url,
                "platform": m.platform or network_of(m.domain),
                "published_at_source": m.published_at_source, "raw": m.raw or {}}
    if not is_scanner(m):
        return {"collection_method": "social", "verification_status": "social_record",
                "connector": "social", "connector_version": "", "url": m.url,
                "domain": m.domain, "canonical_url": m.url, "platform": m.platform,
                "published_at_source": m.published_at_source, "raw": {}}
    internal = INTERNAL_HOST in (m.url or "")
    pl = platform(m)
    domain = m.domain if m.domain and m.domain != INTERNAL_HOST else \
        PLATFORM_DOMAINS.get(pl or "", "")
    url = "" if internal else m.url
    return {"collection_method": "social", "verification_status": "social_record",
            "connector": "social", "connector_version": "", "url": url, "domain": domain,
            "canonical_url": url, "platform": pl,
            "published_at_source": "page_label" if m.published_at_source else None,
            "raw": {}}


def method_key(method: str) -> str:
    return "social" if method in SOCIAL_METHODS else method
