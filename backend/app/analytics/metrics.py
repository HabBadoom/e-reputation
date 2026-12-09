"""Formulas of the Reporting & Analytics module (docs/analytics.md). Pure functions: no
database, no clock, no I/O, so every number shown in a chart can be re-derived by hand.

Counting rules shared with the rest of AynPulse (docs/REPUTATION_METHODOLOGY.md) live in
`app.analytics.filters`: reposts excluded, mentions judged not about the target excluded,
human corrections before the model, publication date before collection date.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

# --- sentiment ------------------------------------------------------------------------------

ANALYSED = ("positive", "negative", "neutral", "mixed")     # `uncertain` / `unanalysed` excluded


def analysed(counts: dict[str, int]) -> int:
    """Mentions with a usable sentiment: positive + negative + neutral + mixed."""
    return sum(counts.get(k, 0) for k in ANALYSED)


def nss(positive: int, negative: int, analysed_total: int, min_sample: int) -> float | None:
    """Net Sentiment Score = (positive − negative) / analysed × 100, in [−100, +100].
    None below `min_sample` analysed mentions (too few to mean anything). Same base as the
    reputation index: reputation = 50 + NSS / 2."""
    if analysed_total < max(min_sample, 1):
        return None
    value = (positive - negative) / analysed_total * 100
    return round(max(-100.0, min(100.0, value)), 1)


# --- comparisons ----------------------------------------------------------------------------


def previous_period(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    """The period of the same length just before [start, end)."""
    return start - (end - start), start


def change(current: float, previous: float) -> float | None:
    """(current − previous) / previous, as a ratio (0.25 = +25 %). None when the previous
    value is 0: the change is undefined ("new" in the interface)."""
    if previous == 0:
        return None
    return round((current - previous) / previous, 4)


def granularity(start: datetime, end: datetime) -> Literal["hour", "day"]:
    """Hourly buckets up to 48 h, daily beyond."""
    return "hour" if end - start <= timedelta(hours=48) else "day"


# --- share of voice -------------------------------------------------------------------------


def share_of_voice(values: dict[str, float], decimals: int = 1) -> dict[str, float]:
    """Percentage of each entity in the total of the entities compared (the brand and its
    followed competitors). Rounded with the largest-remainder method so the shares always
    add up to exactly 100 (or are all 0 when there is nothing)."""
    total = sum(max(v, 0) for v in values.values())
    if total <= 0:
        return {k: 0.0 for k in values}
    unit = 10 ** decimals
    raw = {k: max(v, 0) / total * 100 * unit for k, v in values.items()}
    floors = {k: math.floor(v) for k, v in raw.items()}
    left = 100 * unit - sum(floors.values())
    for k in sorted(raw, key=lambda k: (raw[k] - floors[k], raw[k]), reverse=True)[:left]:
        floors[k] += 1
    return {k: v / unit for k, v in floors.items()}


# --- engagement and reach -------------------------------------------------------------------

REACTION_KEYS = ("reactions", "likes", "score")    # one of them per source
COMMENT_KEYS = ("comments", "replies")
SHARE_KEYS = ("shares",)


def _first(e: dict[str, int], keys: tuple[str, ...]) -> int:
    for k in keys:
        v = e.get(k)
        if isinstance(v, int | float) and v >= 0:
            return int(v)
    return 0


def engagement(e: dict[str, int] | None) -> int | None:
    """Reactions + comments + shares as reported by the source. None when the source reports
    no engagement at all (web articles): unknown, not zero."""
    if not e:
        return None
    keys = REACTION_KEYS + COMMENT_KEYS + SHARE_KEYS
    if not any(k in e for k in keys):
        return None
    return _first(e, REACTION_KEYS) + _first(e, COMMENT_KEYS) + _first(e, SHARE_KEYS)


def engagement_rate(total_engagement: int, reach: int | None) -> float | None:
    """Engagement / reach. Only when the reach is known (views or followers, phase 6)."""
    if not reach:
        return None
    return round(total_engagement / reach, 4)


# --- presence score -------------------------------------------------------------------------

PRESENCE_WEIGHTS = {"volume": 0.30, "engagement": 0.30, "channels": 0.20, "nss": 0.20}


@dataclass(frozen=True)
class PresenceInput:
    volume: int
    engagement: int
    channels: int            # distinct channels with at least one mention
    nss: float | None        # None when the sample is too small


def presence_scores(entities: dict[str, PresenceInput], channels_available: int,
                    weights: dict[str, float] | None = None) -> dict[str, float | None]:
    """0–100 composite, relative to the entities compared (the brand and its followed
    competitors; there is no reliable sector average in Algeria):
      volume and engagement: share of the best entity's value (best = 1);
      channels: distinct channels / channels available to the organisation;
      NSS: mapped from [−100, 100] to [0, 1].
    None for an entity whose NSS is unavailable (sample too small)."""
    w = weights or PRESENCE_WEIGHTS
    if abs(sum(w.values()) - 1) > 1e-6:
        raise ValueError("presence weights must add up to 1")
    top_volume = max((e.volume for e in entities.values()), default=0)
    top_engagement = max((e.engagement for e in entities.values()), default=0)
    out: dict[str, float | None] = {}
    for name, e in entities.items():
        if e.nss is None:
            out[name] = None
            continue
        parts = {
            "volume": e.volume / top_volume if top_volume else 0.0,
            "engagement": e.engagement / top_engagement if top_engagement else 0.0,
            "channels": min(e.channels / channels_available, 1.0) if channels_available else 0.0,
            "nss": (e.nss + 100) / 200,
        }
        out[name] = round(100 * sum(w[k] * parts[k] for k in w), 1)
    return out


# --- growth contribution (waterfall) --------------------------------------------------------


@dataclass(frozen=True)
class WaterfallStep:
    key: str                 # "previous", a channel, or "current"
    base: int                # invisible support bar
    value: int               # visible bar height (always ≥ 0)
    delta: int               # signed change (0 for the two totals)


def waterfall(previous: dict[str, int], current: dict[str, int]) -> list[WaterfallStep]:
    """Previous total → change per channel (largest first) → current total. Each step's
    visible bar starts where the running total was; negative changes go down. By
    construction previous + Σ deltas = current."""
    keys = sorted(set(previous) | set(current),
                  key=lambda k: (-abs(current.get(k, 0) - previous.get(k, 0)), k))
    start, end = sum(previous.values()), sum(current.values())
    steps = [WaterfallStep("previous", 0, start, 0)]
    running = start
    for k in keys:
        d = current.get(k, 0) - previous.get(k, 0)
        if d == 0:
            continue
        steps.append(WaterfallStep(k, min(running, running + d), abs(d), d))
        running += d
    steps.append(WaterfallStep("current", 0, end, 0))
    return steps


# --- hourly anomalies -----------------------------------------------------------------------


@dataclass(frozen=True)
class Anomaly:
    value: int
    mean: float
    std: float
    upper: float
    anomalous: bool


def hourly_anomaly(value: int, same_slot_history: list[int], *, sigmas: float = 2.0,
                   min_count: int = 5) -> Anomaly:
    """Baseline = mean and standard deviation of the same hour on the previous days (7 by
    default). Anomalous when the value exceeds mean + 2σ AND at least `min_count` mentions,
    so 1 → 3 mentions at night is not reported as a surge."""
    n = len(same_slot_history)
    mean = sum(same_slot_history) / n if n else 0.0
    std = math.sqrt(sum((x - mean) ** 2 for x in same_slot_history) / n) if n else 0.0
    upper = mean + sigmas * std
    return Anomaly(value, round(mean, 3), round(std, 3), round(upper, 3),
                   value > upper and value >= min_count)
