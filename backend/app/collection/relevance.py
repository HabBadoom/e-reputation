"""Is a collected item really about the brand, and is it Algerian? (docs/relevance.md)

Deterministic and free: no AI call, so it keeps working when the AI budget is used up, and it
runs before the AI analysis so items set aside cost no AI call.

Each mention gets:
- `geo`: `dz` (an Algerian signal: .dz site, Algerian source, "Algérie"/"الجزائر", a wilaya,
  prices in DA, +213, Darija), `foreign` (no Algerian signal and a foreign one: foreign
  country-code site, foreign source, another country named, English text), else `unknown`.
- `relevance`: `ok`, or why it is set aside:
  - `excluded_word`: one of the brand's exclusion words is in the text;
  - `term_not_found`: the search engine returned it but the brand name is not in it (search
    engines also return near spellings: "La Belle" for "LaBelle");
  - `no_context`: the brand has context words (huile, sucre…), none is in the text and the
    text shows no Algerian sign (a first name or a common word that is also the brand: "Afia");
  - `foreign`: the brand watches its country only and the item is from abroad;
  - `parent`: a comment or reply whose post is set aside (by a rule or a person).
  - a comment or reply is also `foreign` when it is foreign and its post is not Algerian
    (0.27.2), or when it is written in a language not used in Algeria (0.27.3).

A human decision always wins: "about the brand: yes" restores a set-aside mention, "no" hides
one (`MentionAnalysis.corrected_about_target`).

Not checked (kept as `ok`, `geo` still computed): Scanner deliveries (attributed upstream),
comments (they answer a post that named the brand), the brand's own pages and accounts.
"""

import re
import uuid
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collection.text import find_terms, normalize_for_match
from app.db.models import Brand, Mention, Source
from app.modules.monitoring.query_plan import QueryGroup, load_query_plan
from app.nlp.detect import _DARIJA_LATIN as _DARIJA_LATIN_ALL
from app.nlp.detect import _NUMBER_UNIT
from app.nlp.lexicon import DARIJA_MARKERS_ARABIC, ENGLISH_STOPWORDS, FRENCH_STOPWORDS

OK = "ok"
# Search results whose page did not show the brand: the only items kept without seeing its
# name (feeds, social posts and verified pages were matched on their own text).
UNCONFIRMED = frozenset({"snippet_only", "not_found_on_page", "page_unavailable",
                         "blocked_by_robots", "blocked_by_challenge"})
REASONS = ("excluded_word", "term_not_found", "no_context", "foreign", "parent")
GEOS = ("dz", "foreign", "unknown")

DZ_FLAG = "\U0001F1E9\U0001F1FF"      # 🇩🇿

# Two-letter endings that are used as generic names, not for their country.
_GENERIC_CC = {"io", "co", "tv", "me", "ai", "fm", "gg", "cc", "ws", "to", "so", "ly", "la"}

# On text normalised by normalize_for_match: lower case, no accents, أ→ا, ة→ه, ئ→ي.
_DZ_TEXT = re.compile(
    r"(?<![^\W_])(?:"
    r"algerie|algerien(?:ne)?s?|algeria|algerian?s?|dzair|dzayer|bled\s+dz|dj?aza[iy]e?r"
    r"|\d[\d\s.,]*\s?(?:da|dzd|dinars?)"
    r"|الجزاير|جزايري(?:ه|ين|ون)?|دج|دينار"
    r")(?![^\W_])"
    r"|\+\s?213|00\s?213|#dz\b|(?<![^\W_])dz(?![^\W_])")
_FOREIGN_TEXT = re.compile(
    r"(?<![^\W_])(?:"
    r"maroc|marocaine?s?|morocco|moroccan|tunisie|tunisienne?s?|tunisia|tunisian|libye|libya"
    r"|egypte|egypt|egyptian|ghana|ghanaian|rwanda|rwandan|uganda|tanzania|nigeria|nigerian|senegal|cameroun|cameroon"
    r"|cote\s+d.ivoire|ivory\s+coast|kenya|south\s+africa|etats[-\s]unis|united\s+states|usa"
    r"|canada|canadian|quebec|belgique|suisse|espagne|spain|italie|italy|turquie|turkey"
    r"|germany|allemagne|united\s+kingdom|england|london|new\s+york|los\s+angeles|paris"
    r"|casablanca|rabat|marrakech|tunis|sfax|le\s+caire|cairo|dubai|qatar|jordanie|jordanien(?:ne)?s?|amman|irak|iraq|koweit|kuwait|bahrein|bahrain|saudi|arabie\s+saoudite"
    r"|india|pakistan|philippines|indonesia|brazil|bresil|mexico|mexique"
    r"|تونس|تونسي|مصر|مصري|ليبيا|السعوديه|الامارات|دبي|قطر|الكويت|لبنان|الاردن|اردني|العراق|عراقي|البحرين|سلطنه\s+عمان|سوريا|اليمن|موريتانيا|المملكه\s+المغربيه"
    r")(?![^\W_])")


# Algerian sites outside .dz: the name says so, or a known national title.
_DZ_DOMAIN = re.compile(
    r"(?:^|[.-])(?:algerie|algeria|algerien|dzair|dz)(?:[.-]|$)|dz\.(?:com|net)$")
_DZ_SITES = {
    "elwatan.com", "elwatan-dz.com", "echoroukonline.com", "ennaharonline.com", "elkhabar.com",
    "liberte-algerie.com", "lexpressiondz.com", "lequotidien-oran.com", "lesoirdalgerie.com",
    "algerie360.com", "algerie-eco.com", "tsa-algerie.com", "elbilad.net", "el-massa.com",
    "elmoudjahid.com", "interlignes.com", "maghrebemergent.net", "24hdz.com", "visa-algerie.com",
    "radioalgerie.dz", "ouedkniss.com", "jumia.dz", "algerietelecom.dz", "dzfoot.com",
}


def _dz_site(domain: str) -> bool:
    d = (domain or "").lower().removeprefix("www.")
    return d in _DZ_SITES or bool(_DZ_DOMAIN.search(d))


def _cc(domain: str) -> str | None:
    """The country-code ending of a site (`fr` for lemonde.fr, `uk` for bbc.co.uk)."""
    last = (domain or "").lower().rstrip(".").rsplit(".", 1)[-1]
    return last if len(last) == 2 and last.isalpha() else None


# Country editions of one site ("kw.opensooq.com", "jo.opensooq.com"). Only codes that are not
# also a language ("fr.", "ar.", "en.").
_EDITION_CC = {"kw", "jo", "ps", "sa", "ae", "eg", "ma", "tn", "ly", "qa", "bh", "om", "iq",
               "lb", "sy", "ye", "sd", "mr"}


def _foreign_edition(domain: str) -> bool:
    """The edition of a site made for another country. Its pages often list every country in
    their menu, Algeria included: the address says more than the text."""
    parts = (domain or "").lower().removeprefix("www.").split(".")
    return len(parts) >= 3 and parts[0] in _EDITION_CC and not _dz_site(domain)


_WORD = re.compile(r"[^\W\d_][\w'’]*|\w*\d\w*", re.UNICODE)
_ARABIC_CHAR = re.compile(r"[\u0600-\u06ff]")
_INNER_DIGIT = re.compile(r"[a-z][23579][a-z]|^[23579][a-z]{2,}", re.IGNORECASE)
# Darija words that are also common elsewhere ("win", "ki"…): not proof on their own.
_DARIJA_LATIN = _DARIJA_LATIN_ALL - {"win", "ki", "dir", "bla", "ida", "fih", "wla"}


# Words of Moroccan or Tunisian dialect that Algerians hardly use, and Algerian-only words
# that win over them (a text from Oran can say "ديال").
_NEIGHBOUR_ARABIC = {
    "ديال", "ديالي", "ديالك", "ديالو", "ديالها", "ديالنا", "ديالهم", "دابا", "شنو", "مزيان",
    "مزيانة", "هادشي", "غادي", "تيقول", "تيعاون", "كنقول", "برشا", "توا", "نحبو", "ياسر",
}
_DZ_ONLY_ARABIC = {"نتاع", "تاع", "درك", "دروك", "راني", "ماكانش", "ماكاش", "بصح", "قاع",
                   "كيفاش", "واش", "شحال", "الجزاير", "الجزائر", "دج"}


def _language_signs(text: str) -> tuple[bool, bool]:
    """(Darija seen, written in a language not used in Algeria). Algerian texts are in Arabic,
    French, Darija (Arabic letters or Latin letters with digits: "3lach", "sa7a") or Tamazight.
    A long Latin-letter text with almost no French and no Darija (English, Kinyarwanda,
    Twi…) is from elsewhere."""
    words = [w.lower().replace("’", "'") for w in _WORD.findall(text or "")]
    if not words:
        return False, False
    darija = (sum(w in DARIJA_MARKERS_ARABIC for w in words) >= 1
              or len({w for w in words if w in _DARIJA_LATIN}) >= 2)
    if _ARABIC_CHAR.search(text) and not any(w in _DZ_ONLY_ARABIC for w in words) \
            and any(w in _NEIGHBOUR_ARABIC for w in words):
        return False, True          # Moroccan / Tunisian dialect ("ديال", "دابا", "برشا")
    if darija or _ARABIC_CHAR.search(text):
        return darija, False
    latin = [w for w in words if not w.isdigit()]
    french = sum(w in FRENCH_STOPWORDS or w.startswith(("l'", "d'", "j'", "c'", "qu'", "n'"))
                 for w in latin)
    english = sum(w in ENGLISH_STOPWORDS for w in latin)
    if len(latin) >= 5 and english >= 1 and french == 0:     # short English text
        return False, True
    # English with a few words French spells the same ("a", "on", "pour"…): still English.
    if len(latin) >= 5 and english >= 3 and english > french:
        return False, True
    if len(latin) < 8:
        return False, False
    arabizi = sum(bool(_INNER_DIGIT.search(w)) and not _NUMBER_UNIT.fullmatch(w)
                  for w in latin)
    return False, french / len(latin) < 0.05 and arabizi < 2


# Someone stating another nationality, not just naming a country.
_FOREIGN_IDENTITY = re.compile(
    r"المملكه\s+المغربيه|عاش\s+الملك|الله\s+الوطن\s+الملك|(?<![^\W_])(?:dima\s+maghrib"
    r"|vive\s+le\s+maroc|vive\s+la\s+tunisie|tahya\s+tounes)(?![^\W_])")


def foreign_language(text: str) -> bool:
    """Written in a language not used in Algeria (English…), or stating another nationality;
    not just naming a country."""
    return _language_signs(text)[1] or bool(_FOREIGN_IDENTITY.search(normalize_for_match(text)))


def geo_of(*, domain: str, text: str, wilayas: Iterable[str] = (),
           source_country: str | None = None) -> str:
    cc = _cc(domain)
    norm = normalize_for_match(text)
    if _foreign_edition(domain):
        return "foreign"
    darija, foreign_language = _language_signs(text)
    if (cc == "dz" or _dz_site(domain) or source_country == "DZ" or list(wilayas)
            or darija or DZ_FLAG in (text or "")):
        return "dz"
    # Naming Algeria makes a French or Arabic text Algerian, not an English one: "Malik
    # Rebrab – CEO, Cevital Group (Algeria)" in a list of North African nominees is foreign
    # press (it stays listed for the brand itself: see `relevance_of`).
    if _DZ_TEXT.search(norm) and not foreign_language:
        return "dz"
    if ((cc and cc not in _GENERIC_CC) or (source_country and source_country != "DZ")
            or _FOREIGN_TEXT.search(norm) or foreign_language):
        return "foreign"
    return "unknown"


def names_algeria(text: str) -> bool:
    return bool(_DZ_TEXT.search(normalize_for_match(text)))


# Words that make a tracked name a place ("Météo Ifri", "Tizi N'Berber", "Auberge de jeunes
# N'Gaous", "N'Gaous, Algeria"), on the normalised text.
_PLACE_BEFORE = (
    r"(?:meteo|weather|previsions?|temperatures?|climat|auberge(?:\s+de\s+jeunes(?:se)?)?"
    r"|hotels?|hostels?|communes?|village|daira|douar|ville|tizi\s+n'?|ait|ath|beni|oued|ain"
    r"|bordj|sidi|draa|hammam|طقس|الطقس|بلديه|قريه|دايره)")
_PLACE_LINK = r"(?:\s+(?:a|de|d'|du|in|of))?\s*"
_PLACE_AFTER = r"\s*[,\-–]\s*(?:algerie|algeria|الجزاير)"
# Price, weight, volume: a product, not a place or a word.
_COMMERCE = re.compile(r"(?<![^\W_])(?:\d+\s?(?:da|dzd|دج|دينار)|prix|سعر|promo|كلغ|kg|litres?"
                       r"|لتر|cl|ml)(?![^\W_])")


WEB = ("serper", "rss")          # web pages and feeds, not social networks


def place_use(text: str, terms: Iterable[str]) -> bool:
    """The tracked name is used as a place name somewhere in the text."""
    norm = normalize_for_match(text)
    for term in terms:
        t = re.escape(normalize_for_match(term)).replace(r"\ ", r"\s+")
        if not t:
            continue
        if re.search(rf"(?<![^\W_]){_PLACE_BEFORE}{_PLACE_LINK}{t}(?![^\W_])", norm) or \
                re.search(rf"(?<![^\W_]){t}{_PLACE_AFTER}(?![^\W_])", norm):
            return True
    return False


def relevance_of(*, text: str, group: QueryGroup | None, geo: str, country_only: bool,
                 checked: bool, context_found: Iterable[str] = (),
                 unconfirmed: bool = True, strict: bool = False) -> str:
    """`checked` False for items the rules do not apply to (Scanner, comments, own pages).
    `context_found`: context words seen on the full page at collection (only an excerpt of
    the page is stored)."""
    if geo == "foreign" and group is not None and group.entity_type != "competitor" \
            and names_algeria(text):
        # Foreign press about the Algerian brand itself ("Cevital Group (Algeria)"): kept,
        # zone foreign. A competitor's name is too often a common word for this.
        geo = "dz"
    if checked and group is not None:
        if group.exclude and find_terms(text, group.exclude):
            return "excluded_word"
        if unconfirmed and not find_terms(text, group.terms):
            return "term_not_found"
        if country_only and geo == "foreign":
            return "foreign"        # the clearer reason when both apply
        seen = {normalize_for_match(w) for w in context_found}
        has_context = bool(group.context) and (bool(find_terms(text, group.context)) or any(
            normalize_for_match(w) in seen for w in group.context))
        # Context words only settle doubtful cases: in an Algerian text, the name is the brand
        # (a Cevital video about glass or hiring names no "huile" and is still Cevital)…
        if geo != "dz" and group.context and not has_context:
            return "no_context"
        # …unless the name is used as a place ("Météo Ifri", "Tizi N'Berber"), or it is a
        # competitor's name on a web page (`strict`: "Amazigh (Berber) women", "Gâteaux
        # Sola | N'Gaous") with neither a context word nor a price or quantity.
        if not has_context and place_use(text, group.terms):
            return "no_context"
        if strict and group.context and not has_context \
                and not _COMMERCE.search(normalize_for_match(text)):
            return "no_context"
    if country_only and geo == "foreign" and checked:
        return "foreign"
    return OK


def _text(m: Mention) -> str:
    parts = [m.title or "", m.snippet or "", m.original_text or ""]
    return "\n".join(dict.fromkeys(p for p in parts if p))


def assess(db: Session, tenant_id: uuid.UUID, brand_id: uuid.UUID,
           ids: Iterable[uuid.UUID] | None = None) -> dict[str, int]:
    """(Re)compute `geo` and `relevance` for a brand's mentions (all of them, or `ids`).
    Returns how many mentions ended in each state."""
    brand = db.get(Brand, brand_id)
    if brand is None or brand.tenant_id != tenant_id:
        return {}
    country_only = bool(brand.country_only) and brand.country == "DZ"
    # The brand's names and words (competitors included): the same for all its projects.
    whole = SimpleNamespace(brand_id=brand_id, tenant_id=tenant_id, include_competitors=True)
    plan = load_query_plan(db, whole)  # type: ignore[arg-type]
    # The brand's context words describe its sector ("huile", "sucre"): competitors share it,
    # and their names are just as often first names or common words ("Afia", "LaBelle").
    sector = next((g.context for g in plan if g.entity_type == "brand"), [])
    groups = {(g.entity_type, g.entity_name):
              replace(g, context=g.context or sector) if g.entity_type == "competitor" else g
              for g in plan}
    sources = {s.id: s for s in db.scalars(select(Source).where(Source.tenant_id == tenant_id))}

    stmt = select(Mention).where(Mention.tenant_id == tenant_id, Mention.brand_id == brand_id)
    if ids is not None:
        id_list = list(ids)
        if not id_list:
            return {}
        stmt = stmt.where(Mention.id.in_(id_list))
    counts: dict[str, int] = {}
    now = datetime.now(UTC)
    from app.db.models import MentionAnalysis

    def human(mid: uuid.UUID) -> str | None:
        a = db.get(MentionAnalysis, mid)
        return a.corrected_about_target if a else None

    def thread(pid: uuid.UUID) -> tuple[bool, str | None]:
        """(set aside, geo of the post) for a comment or reply whose parent is `pid`.
        A reply's parent is a comment: the chain is followed up to the post, so a reply goes
        with its post whatever order the pass takes; a person's "not the brand" on any
        comment of the chain sets the replies under it aside too."""
        mid: uuid.UUID | None = pid
        for _ in range(8):
            p = db.get(Mention, mid) if mid else None
            if p is None:
                return False, None
            h = human(p.id)
            if h == "no":
                return True, p.geo
            if p.parent_mention_id is None:      # the post
                if h == "yes":                   # a person kept it: its thread comes along
                    return False, "dz"
                return p.relevance != OK, p.geo
            mid = p.parent_mention_id
        return False, None

    # Posts first, so their comments see their new state.
    rows = db.scalars(stmt.order_by(Mention.parent_mention_id.is_not(None))).all()
    for m in rows:
        src = sources.get(m.source_id) if m.source_id else None
        body = _text(m)
        geo = geo_of(domain=m.domain, text=body, wilayas=m.wilayas or (),
                     source_country=src.country if src else None)
        checked = (m.collection_method != "scanner" and m.parent_mention_id is None
                   and not (src is not None and src.match_mode == "brand")
                   and m.verification_status != "pending_render")
        group = groups.get((m.entity_type, m.entity_name))
        rel = relevance_of(text=body, group=group, geo=geo, country_only=country_only,
                           checked=checked, context_found=(m.raw or {}).get("context_found") or (),
                           unconfirmed=m.verification_status in UNCONFIRMED,
                           strict=m.entity_type == "competitor" and m.connector in WEB)
        if rel == OK and m.parent_mention_id is not None:
            aside, post_geo = thread(m.parent_mention_id)
            if aside:
                rel = "parent"
            else:
                if geo != "dz" and post_geo == "dz" and not foreign_language(body):
                    # Under an Algerian post, a comment that only names another country
                    # ("le rachat d'Evcon en Allemagne", "يا مصر") is Algerian too.
                    geo = "dz"
                if country_only and geo == "foreign" \
                        and not (src is not None and src.match_mode == "brand") \
                        and human(m.id) != "yes":
                    # Foreign under a post that is not clearly Algerian (an English thread
                    # under a video a common word like "Burn" brought in), or written in a
                    # language not used in Algeria (English) even under an Algerian post.
                    rel = "foreign"
        if (m.geo, m.relevance) != (geo, rel) or m.relevance_checked_at is None:
            m.geo, m.relevance, m.relevance_checked_at = geo, rel, now
        counts[rel] = counts.get(rel, 0) + 1
    db.flush()
    return counts


def reassess_later(db: Session, tenant_id: uuid.UUID, brand_id: uuid.UUID) -> None:
    """Re-check a brand's mentions in the background (its names, words or zone changed)."""
    from app.jobs.queue import enqueue
    enqueue(db, "relevance.assess", {"brand_id": str(brand_id)}, tenant_id=tenant_id,
            max_attempts=3)


def assess_new(db: Session, tenant_id: uuid.UUID, ids: Iterable[uuid.UUID]) -> None:
    """Check freshly collected mentions at once, before they can be seen. Without this they
    waited for the AI analysis job (which can lag hours when the queue or the AI budget is
    full) and showed as kept meanwhile."""
    ids = list(ids)
    if not ids:
        return
    brands = db.execute(select(Mention.brand_id, Mention.id).where(
        Mention.tenant_id == tenant_id, Mention.id.in_(ids))).all()
    for brand_id in {b for b, _ in brands}:
        assess(db, tenant_id, brand_id, [i for b, i in brands if b == brand_id])
