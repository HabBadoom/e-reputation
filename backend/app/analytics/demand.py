"""Dimension `demand` (one-page Sales, docs/analytics.md): signals of demand expressed online.

Keys taken from the AI's intents: `purchase` (purchase_intent) and `comparison`. Keys taken
from a lexicon (French, Arabic, Darija in Arabic letters, Arabizi; validated on 2026-12-19):
`price`, `availability`, `point_of_sale`, `delivery`, `promotion`, applied to comments only
(brands' and resellers' own posts would inflate the demand). Computed when read, like
`WORDS`: no column, no migration. `SQL` and `keys()` normalise the text the same way (lower
case, accents and Arabic letter variants folded) so the tests check what the database does.
"""

import re

LEXICON: dict[str, list[str]] = {
    "price": [
        "c'est combien", "combien ça coûte", "combien ca coute", "quel prix", "le prix", "tarif",
        "trop cher", "moins cher",
        "سعر", "السعر", "الثمن", "بكم", "كم سعر", "غالي", "رخيص",
        "شحال", "بشحال", "قداش", "السومة", "غالية",
        "ch7al", "chhal", "bch7al", "9adach", "souma", "ghali", "ghalia",
    ],
    "availability": [
        "disponible", "dispo", "en stock", "rupture", "introuvable", "on ne trouve pas",
        "pénurie",
        "متوفر", "متوفرة", "غير متوفر", "نفاد", "ندرة", "انقطاع",
        "ماكانش", "ماكاش", "ما لقيتش", "مالقيتهاش", "مقطوعة",
        "makanch", "makach", "ma l9itch", "mal9itech",
        "متلقاها", "ما تلقاهاش", "matel9ahach",                 # added 2026-12-19
        "وين راه", "وين راهي", "وين راهو", "win rah", "win rahi", "win rahou", "fin rah",
        "fin rahi",
        "où est passé", "où sont passés", "on ne trouve plus", "on trouve plus",
    ],
    "point_of_sale": [
        "où trouver", "où acheter", "où se procurer", "point de vente", "magasin", "supérette",
        "superette", "grossiste", "revendeur", "épicerie",
        "أين أجد", "أين يباع", "نقطة بيع", "متجر", "موزع",
        "وين نلقاها", "وين نلقاه", "وين نشريها", "وين تتباع", "الحانوت",
        "win nel9aha", "win nl9aha", "win nechriha", "7anout", "hanout",
    ],
    "delivery": [
        "livraison", "livrer", "livrez", "expédition", "commander",
        "توصيل", "التوصيل", "شحن",
        "توصلو", "ليفريزو", "ليفريزون",
        "twaslo", "tewslou", "livriw",
    ],
    "promotion": [
        "promo", "promotion", "réduction", "remise", "soldes", "code promo", "cadeau", "concours",
        "تخفيض", "تخفيضات", "عرض خاص", "عروض", "هدية", "مسابقة", "مجانا",
        "بروموسيون", "صولد",
        "solde", "tkhfidh", "hadiya",
    ],
}
# A price written out: "120 DA", "350dzd", "200 دج".
PRICE_AMOUNT = r"[0-9]+ ?(da|dzd|دج)"
INTENT_KEYS = {"purchase": "purchase_intent", "comparison": "comparison"}
KEYS = ("purchase", "comparison", *LEXICON)

# Folding shared by SQL (translate) and Python (str.translate).
_FROM = "àáâäãèéêëìíîïòóôöùúûüçأإآٱةى’"
_TO = "aaaaaeeeeiiiioooouuuucااااهي'"
_DROP = "ـ\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652"     # tatweel and harakat
_TABLE = str.maketrans(_FROM, _TO, _DROP)
# Word edges: not a letter (Latin or Arabic) nor a digit.
_EDGE = "[^a-z0-9ء-ي]"


def fold(text: str) -> str:
    return " ".join((text or "").lower().translate(_TABLE).split())


def _pattern(key: str) -> str:
    terms = sorted({fold(t) for t in LEXICON[key]}, key=len, reverse=True)
    body = "|".join(re.escape(t).replace("\\ ", " ") for t in terms)
    if key == "price":
        body = f"{body}|{PRICE_AMOUNT}"
    return f"(^|{_EDGE})({body})({_EDGE}|$)"


PATTERNS = {k: _pattern(k) for k in LEXICON}
_COMPILED = {k: re.compile(p) for k, p in PATTERNS.items()}


def keys(text: str, intents: list[str] | tuple[str, ...] = (), *,
         comment: bool = True) -> list[str]:
    """The demand keys of a mention, as the SQL expression finds them."""
    out = [k for k, i in INTENT_KEYS.items() if i in intents]
    if comment:
        t = fold(text)
        out += [k for k, rx in _COMPILED.items() if rx.search(t)]
    return out


def _sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def sql(content: str, intents: str) -> str:
    """The SQL array of demand keys (`content` and `intents` are filters.py expressions)."""
    text = (f"regexp_replace(translate(lower(coalesce(m.original_text, '')), "
            f"{_sql_str(_FROM + _DROP)}, {_sql_str(_TO)}), '\\s+', ' ', 'g')")
    parts = [f"CASE WHEN {_sql_str(i)} = ANY({intents}) THEN {_sql_str(k)} END"
             for k, i in INTENT_KEYS.items()]
    parts += [f"CASE WHEN ({content}) = 'comment' AND {text} ~ {_sql_str(p)} "
              f"THEN {_sql_str(k)} END" for k, p in PATTERNS.items()]
    return f"array_remove(ARRAY[{', '.join(parts)}]::text[], NULL)"
