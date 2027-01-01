"""Alert titles and bodies in French, Arabic and English, built only from measured facts
(counts, baselines, sources). Brand / topic names come from the tenant's own data and are
escaped by every renderer (email HTML, web UI)."""

from typing import Any

_T: dict[str, dict[str, tuple[str, str]]] = {
    "negative_mention": {
        "fr": ("Mention négative : {brand}",
               "Une mention négative de {brand} a été publiée sur {domain}."),
        "ar": ("إشارة سلبية: {brand}",
               "نُشرت إشارة سلبية إلى {brand} على {domain}."),
        "en": ("Negative mention: {brand}",
               "A negative mention of {brand} was published on {domain}."),
    },
    "negative_spike": {
        "fr": ("Hausse des mentions négatives : {brand}",
               "{count} mentions négatives aujourd'hui contre {expected} par jour en "
               "moyenne."),
        "ar": ("ارتفاع الإشارات السلبية: {brand}",
               "{count} إشارات سلبية اليوم مقابل متوسط {expected} يوميًا."),
        "en": ("Negative mentions rising: {brand}",
               "{count} negative mentions today versus {expected} per day on average."),
    },
    "crisis": {
        "fr": ("Crise potentielle ({severity}) : {brand}",
               "{count} mentions négatives aujourd'hui (moyenne habituelle "
               "{expected}), soit {share} % des mentions du jour, sur {domains} "
               "sources distinctes. Intentions de boycott ou d'escalade : {escalation}"
               " %."),
        "ar": ("أزمة محتملة ({severity}): {brand}",
               "{count} إشارات سلبية اليوم (المتوسط المعتاد {expected})، أي {share}٪ "
               "من إشارات اليوم، عبر {domains} مصادر مختلفة. نوايا المقاطعة أو "
               "التصعيد: {escalation}٪."),
        "en": ("Potential crisis ({severity}): {brand}",
               "{count} negative mentions today (usual average {expected}), {share}% "
               "of today's mentions, across {domains} distinct sources. Boycott or "
               "escalation intent: {escalation}%."),
    },
    "emerging_topic": {
        "fr": ("Sujet émergent : « {topic} » ({brand})",
               "Le sujet « {topic} » apparaît dans {count} mentions aujourd'hui contre"
               " {expected} par jour en moyenne."),
        "ar": ("موضوع ناشئ: «{topic}» ({brand})",
               "يظهر موضوع «{topic}» في {count} إشارات اليوم مقابل متوسط {expected} "
               "يوميًا."),
        "en": ("Emerging topic: “{topic}” ({brand})",
               "The topic “{topic}” appears in {count} mentions today versus "
               "{expected} per day on average."),
    },
    "competitor_spike": {
        "fr": ("Pic d'activité du concurrent {competitor}",
               "{count} mentions de {competitor} aujourd'hui contre {expected} par "
               "jour en moyenne, dont {negative} négatives."),
        "ar": ("ذروة نشاط المنافس {competitor}",
               "{count} إشارات إلى {competitor} اليوم مقابل متوسط {expected} يوميًا، "
               "منها {negative} سلبية."),
        "en": ("Activity spike for competitor {competitor}",
               "{count} mentions of {competitor} today versus {expected} per day on "
               "average, {negative} of them negative."),
    },
    "run_failed": {
        "fr": ("Recherche non aboutie : {project}",
               "La dernière recherche de « {project} » n'a pas pu aboutir. Des "
               "mentions peuvent manquer sur cette période."),
        "ar": ("بحث لم يكتمل: {project}",
               "لم يكتمل آخر بحث لـ«{project}». قد تنقص بعض الإشارات في هذه الفترة."),
        "en": ("Search not completed: {project}",
               "The last search of “{project}” could not finish. Some mentions may be "
               "missing for this period."),
    },
    "source_failing": {
        "fr": ("Site qui ne répond plus : {domain}",
               "{domain} ne répond plus depuis plusieurs essais. Ses nouvelles "
               "publications peuvent manquer."),
        "ar": ("موقع لا يستجيب: {domain}",
               "لم يعد {domain} يستجيب بعد عدة محاولات. قد تنقص منشوراته الجديدة."),
        "en": ("Site not responding: {domain}",
               "{domain} has not responded for a while. Its new publications may be "
               "missing."),
    },
}


def describe(event: str, data: dict[str, Any], locale: str) -> tuple[str, str]:
    lang = locale if locale in ("fr", "ar", "en") else "fr"
    title, body = _T[event][lang]
    fmt = {k: ("" if v is None else v) for k, v in data.items()}

    class _Safe(dict):
        def __missing__(self, key: str) -> str:
            return "?"
    return title.format_map(_Safe(fmt))[:300], body.format_map(_Safe(fmt))
