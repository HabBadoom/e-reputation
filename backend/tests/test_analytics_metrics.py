"""Formulas of the analytics module (app/analytics/metrics.py): pure, no database."""

from datetime import UTC, datetime, timedelta

import pytest

from app.analytics import metrics as mx


def test_nss_bounds_and_sample():
    assert mx.nss(10, 0, 10, 10) == 100.0
    assert mx.nss(0, 10, 10, 10) == -100.0
    assert mx.nss(3, 1, 10, 10) == 20.0
    assert mx.nss(3, 1, 9, 10) is None                 # below the minimum sample
    assert mx.nss(0, 0, 0, 0) is None                  # nothing analysed
    assert mx.analysed({"positive": 2, "negative": 1, "neutral": 3, "mixed": 1,
                        "uncertain": 5, "unanalysed": 9}) == 7


def test_previous_period_has_the_same_length():
    s, e = datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 8, 6, tzinfo=UTC)
    ps, pe = mx.previous_period(s, e)
    assert pe == s and pe - ps == e - s
    assert mx.granularity(s, s + timedelta(hours=48)) == "hour"
    assert mx.granularity(s, s + timedelta(hours=49)) == "day"


def test_change_handles_zero():
    assert mx.change(150, 100) == 0.5
    assert mx.change(50, 100) == -0.5
    assert mx.change(10, 0) is None
    assert mx.change(0, 0) is None


@pytest.mark.parametrize("values", [
    {"a": 1, "b": 1, "c": 1},
    {"a": 7, "b": 2, "c": 1, "d": 3},
    {"Djezzy": 1234, "Ooredoo": 987, "Mobilis": 3},
    {"a": 1},
])
def test_share_of_voice_adds_up_to_100(values):
    sov = mx.share_of_voice(values)
    assert round(sum(sov.values()), 6) == 100.0
    assert all(v >= 0 for v in sov.values())


def test_share_of_voice_empty():
    assert mx.share_of_voice({"a": 0, "b": 0}) == {"a": 0.0, "b": 0.0}
    assert mx.share_of_voice({"a": 3, "b": 1}) == {"a": 75.0, "b": 25.0}


def test_engagement_unknown_is_not_zero():
    assert mx.engagement(None) is None
    assert mx.engagement({}) is None
    assert mx.engagement({"views": 900}) is None               # views are reach, not engagement
    assert mx.engagement({"likes": 10, "comments": 2, "shares": 1}) == 13
    assert mx.engagement({"reactions": 5, "replies": 3}) == 8
    assert mx.engagement({"score": 4}) == 4
    assert mx.engagement_rate(50, None) is None
    assert mx.engagement_rate(50, 1000) == 0.05


def test_presence_scores_relative_to_compared_entities():
    s = mx.presence_scores({
        "Djezzy": mx.PresenceInput(volume=200, engagement=1000, channels=4, nss=20.0),
        "Ooredoo": mx.PresenceInput(volume=100, engagement=2000, channels=2, nss=-20.0),
        "Mobilis": mx.PresenceInput(volume=5, engagement=0, channels=1, nss=None),
    }, channels_available=4)
    # Djezzy: 0.3×1 + 0.3×0.5 + 0.2×1 + 0.2×0.6 = 0.77
    assert s["Djezzy"] == 77.0
    # Ooredoo: 0.3×0.5 + 0.3×1 + 0.2×0.5 + 0.2×0.4 = 0.63
    assert s["Ooredoo"] == 63.0
    assert s["Mobilis"] is None
    with pytest.raises(ValueError):
        mx.presence_scores({}, 4, {"volume": 1, "engagement": 1, "channels": 0, "nss": 0})


def test_waterfall_start_plus_deltas_is_end():
    prev = {"facebook": 100, "web": 50, "tiktok": 10}
    cur = {"facebook": 80, "web": 90, "instagram": 30}
    steps = mx.waterfall(prev, cur)
    assert steps[0].key == "previous" and steps[0].value == 160
    assert steps[-1].key == "current" and steps[-1].value == 200
    assert steps[0].value + sum(s.delta for s in steps[1:-1]) == steps[-1].value
    assert [s.key for s in steps[1:-1]] == ["web", "instagram", "facebook", "tiktok"]
    running = steps[0].value
    for s in steps[1:-1]:
        assert s.value == abs(s.delta) and s.base == min(running, running + s.delta)
        running += s.delta


def test_hourly_anomaly():
    history = [10, 12, 8, 11, 9, 10, 10]
    a = mx.hourly_anomaly(30, history)
    assert a.mean == 10.0 and a.anomalous and a.upper < 30
    assert not mx.hourly_anomaly(12, history).anomalous
    assert not mx.hourly_anomaly(3, [0] * 7).anomalous         # under the absolute minimum
    assert mx.hourly_anomaly(6, [0] * 7).anomalous
    assert not mx.hourly_anomaly(4, []).anomalous
