"""Social networks by the address of a page: a video or a post found by a web search belongs to
its network, not to the press."""

NETWORK_HOSTS = {
    "facebook.com": "facebook", "fb.com": "facebook", "fb.watch": "facebook",
    "youtube.com": "youtube", "youtu.be": "youtube", "tiktok.com": "tiktok",
    "instagram.com": "instagram", "linkedin.com": "linkedin", "reddit.com": "reddit",
    "x.com": "x", "twitter.com": "x",
}


def network_of(domain: str | None) -> str | None:
    """"facebook" for "m.facebook.com"; None for any other site."""
    return NETWORK_HOSTS.get(".".join((domain or "").lower().rstrip(".").split(".")[-2:]))


def sql_network(column: str) -> str:
    """The same rule as an SQL expression (NULL for any other site)."""
    site = rf"substring(lower({column}) from '([^.]+[.][^.]+)$')"
    cases = " ".join(f"WHEN '{host}' THEN '{name}'" for host, name in NETWORK_HOSTS.items())
    return f"(CASE {site} {cases} END)"
