"""Turn a brand's catalog into the search expressions a monitoring run will use.

Deterministic, provider-neutral and explainable: the UI shows exactly what will be searched.
Connectors (Milestone 3) translate each group into their own query syntax.
"""

from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collection.text import find_terms
from app.db.models import Brand, BrandAlias, BrandKeyword, Competitor, MonitoringProject, Product

MAX_TERMS_PER_GROUP = 40


@dataclass
class QueryGroup:
    entity_type: str            # brand | product | competitor
    entity_name: str
    terms: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    # Brand only: when set, an item matched through `terms` must also name one of these
    # ("brand AND (huile OR sucre …)").
    context: list[str] = field(default_factory=list)

    def as_search_string(self) -> str:
        """Generic boolean form ("a" OR "b") ("x" OR "y") -"c"; providers may differ."""
        inc = " OR ".join(f'"{t}"' for t in self.terms)
        ctx = " OR ".join(f'"{t}"' for t in self.context)
        exc = " ".join(f'-"{t}"' for t in self.exclude)
        parts = [f"({inc})", f"({ctx})" if ctx else "", exc]
        return " ".join(p for p in parts if p) if self.terms else ""

    def context_ok(self, *texts: str) -> bool:
        """True when the group has no context words or one of the texts names one."""
        if not self.context:
            return True
        return any(t and find_terms(t, self.context) for t in texts)

    def to_dict(self) -> dict:
        return {**asdict(self), "search_string": self.as_search_string()}


def plain_queries(plan: list[QueryGroup]) -> list[tuple[QueryGroup, str]]:
    """One term per query, without operators, for providers that refuse them (a free Serper
    account). Interleaved across groups (first term of each, then the second…) so that a capped
    budget still searches every entity. Exclusions and context words are applied afterwards,
    on the results, by the collection itself."""
    lists = [[(g, t) for t in g.terms] for g in plan if g.terms]
    out: list[tuple[QueryGroup, str]] = []
    seen: set[str] = set()
    for i in range(max((len(x) for x in lists), default=0)):
        for x in lists:
            if i < len(x) and x[i][1].casefold() not in seen:
                seen.add(x[i][1].casefold())
                out.append(x[i])
    return out


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for i in items:
        k = " ".join(i.split()).casefold()
        if k and k not in seen:
            seen.add(k)
            out.append(" ".join(i.split()))
    return out[:MAX_TERMS_PER_GROUP]


def build_query_plan(*, brand_name: str, brand_aliases: list[str],
                     products: list[tuple[str, list[str]]],
                     competitors: list[tuple[str, list[str]]],
                     include_keywords: list[str], exclude_keywords: list[str],
                     context_keywords: list[str] | None = None) -> list[QueryGroup]:
    exclude = _dedupe(exclude_keywords)
    groups = [QueryGroup("brand", brand_name,
                         _dedupe([brand_name, *brand_aliases, *include_keywords]), exclude,
                         _dedupe(context_keywords or []))]
    for name, aliases in products:
        groups.append(QueryGroup("product", name, _dedupe([name, *aliases]), exclude))
    for name, aliases in competitors:
        groups.append(QueryGroup("competitor", name, _dedupe([name, *aliases]), exclude))
    return groups


def load_query_plan(db: Session, project: MonitoringProject) -> list[QueryGroup]:
    brand = db.get(Brand, project.brand_id)
    assert brand is not None

    def by_brand(model):  # noqa: ANN001, ANN202
        return select(model).where(model.brand_id == brand.id,
                                   model.tenant_id == project.tenant_id)

    aliases = [a.alias for a in db.scalars(by_brand(BrandAlias).order_by(BrandAlias.created_at))]
    products = [(p.name, list(p.aliases or [])) for p in db.scalars(
        by_brand(Product).order_by(Product.name))]
    competitors = [(c.name, list(c.aliases or [])) for c in db.scalars(
        by_brand(Competitor).order_by(Competitor.name))] if project.include_competitors else []
    kws = list(db.scalars(by_brand(BrandKeyword).order_by(BrandKeyword.created_at)))
    return build_query_plan(
        brand_name=brand.name, brand_aliases=aliases, products=products,
        competitors=competitors,
        include_keywords=[k.expression for k in kws if k.kind == "include"],
        exclude_keywords=[k.expression for k in kws if k.kind == "exclude"],
        context_keywords=[k.expression for k in kws if k.kind == "context"],
    )

