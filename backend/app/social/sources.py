"""Validation and normalisation of social source addresses and queries (API and automation)."""

import re
from urllib.parse import quote, urlsplit

from app.connectors.base import ConnectorError
from app.connectors.youtube import channel_ref
from app.core.errors import AppError

QUERY_KINDS = ("tiktok_profile", "tiktok_hashtag", "tiktok_search", "reddit_community",
               "reddit_search", "youtube_search", "instagram_hashtag")
IG_RESERVED = {"p", "reel", "reels", "explore", "stories", "accounts", "tv", "direct",
               "about", "legal", "developer", "web", "challenge", "privacy", "emails", "ar"}


def _fb_url(raw: str, *, group: bool) -> str:
    p = urlsplit(raw.strip())
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not (host == "facebook.com"
                                                  or host.endswith(".facebook.com")):
        raise AppError("Enter a facebook.com address", code="invalid_url", status_code=422)
    path = p.path.rstrip("/")
    if group != path.startswith("/groups/") or path in ("", "/groups"):
        raise AppError("Enter the address of a public group (facebook.com/groups/…)" if group
                       else "Enter the address of a public Page (not a group)",
                       code="invalid_url", status_code=422)
    if "/posts/" in path or "/permalink" in path:
        raise AppError("Enter the Page or group address, not a post", code="invalid_url",
                       status_code=422)
    return f"https://www.facebook.com{path}/"


def instagram_url(raw: str) -> str:
    """Public account address from an instagram.com link or an @handle."""
    raw = raw.strip()
    if raw.startswith("@") or re.fullmatch(r"[A-Za-z0-9_.]{1,30}", raw):
        handle = raw.lstrip("@")
    else:
        p = urlsplit(raw)
        host = (p.hostname or "").lower()
        parts = [x for x in p.path.split("/") if x]
        if p.scheme not in ("http", "https") or not (host == "instagram.com"
                                                      or host.endswith(".instagram.com")) \
                or not parts or parts[0].lower() in IG_RESERVED:
            raise AppError("Enter an Instagram account (instagram.com/name or @name)",
                           code="invalid_url", status_code=422)
        handle = parts[0]
    if not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", handle) or handle.lower() in IG_RESERVED:
        raise AppError("Enter an Instagram account (instagram.com/name or @name)",
                       code="invalid_url", status_code=422)
    return f"https://www.instagram.com/{handle}/"


def _clean_query(q: str, kind: str) -> str:
    q = " ".join(q.split())
    if kind == "tiktok_profile":
        q = q.lstrip("@")
        if not re.fullmatch(r"[\w.]{2,24}", q):
            raise AppError("Enter a TikTok username, e.g. @ooredoo_dz", code="invalid_query",
                           status_code=422)
    elif kind == "tiktok_hashtag" or kind == "instagram_hashtag":
        q = q.lstrip("#")
        if not re.fullmatch(r"[\w؀-ۿ]{2,100}", q):
            raise AppError("Enter one hashtag, without spaces", code="invalid_query",
                           status_code=422)
    elif kind == "reddit_community":
        q = q.removeprefix("r/").removeprefix("/r/")
        if not re.fullmatch(r"\w{2,21}", q):
            raise AppError("Enter a subreddit name, e.g. algeria", code="invalid_query",
                           status_code=422)
    elif len(q) < 2:
        raise AppError("Enter a search query", code="invalid_query", status_code=422)
    return q


def normalize(kind: str, url: str, query: str) -> tuple[str, str]:
    """(url, query) to store; the URL is the real page of what is followed."""
    if kind in ("facebook_page", "facebook_group"):
        return _fb_url(url, group=kind == "facebook_group"), ""
    if kind == "linkedin_company":
        p = urlsplit(url.strip())
        m = re.match(r"^/(company|school|showcase)/([^/]+)", p.path or "")
        if not ((p.hostname or "").endswith("linkedin.com") and m):
            raise AppError("Enter a company page address (linkedin.com/company/…)",
                           code="invalid_url", status_code=422)
        return f"https://www.linkedin.com/{m.group(1)}/{m.group(2)}/", ""
    if kind == "instagram_profile":
        return instagram_url(url), ""
    if kind == "youtube_channel":
        try:
            ref = channel_ref(url)
        except ConnectorError as e:
            raise AppError(str(e).split(": ", 1)[-1], code="invalid_url", status_code=422) from e
        return ("https://www.youtube.com/" + (f"channel/{ref['id']}" if "id" in ref
                                              else ref["forHandle"])), ""
    q = _clean_query(query or url, kind)
    return {
        "tiktok_profile": f"https://www.tiktok.com/@{q}",
        "instagram_hashtag": f"https://www.instagram.com/explore/tags/{quote(q)}/",
        "tiktok_hashtag": f"https://www.tiktok.com/tag/{quote(q)}",
        "tiktok_search": f"https://www.tiktok.com/search?q={quote(q)}",
        "reddit_community": f"https://www.reddit.com/r/{q}/",
        "reddit_search": f"https://www.reddit.com/search/?q={quote(q)}",
        "youtube_search": f"https://www.youtube.com/results?search_query={quote(q)}",
    }[kind], q


