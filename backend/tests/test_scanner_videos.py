"""AynPulse Scanner, screen recordings (0.32.0): upload in parts, cut into screenshots, video
deleted; which images are kept; access rules and limits."""

import io
import uuid
from datetime import UTC, datetime
from fractions import Fraction

import numpy as np
import pytest

from app.core.config import get_settings
from app.scanner import video_cut, videos
from app.scanner.extraction import dates
from app.scanner.storage import StorageError, get_storage
from tests.conftest import drain
from tests.test_scanner import scanner_signup
from tests.test_scanner_uploads import current

S = "/api/v1/scanner"
ROWS = video_cut.ROWS


# ---- which images are kept (pure) -----------------------------------------------------------
def _tall(seed=1, screens=8):
    return np.random.default_rng(seed).random((ROWS * screens, video_cut.COLS)) * 255


def _view(tall, offset):
    return tall[offset:offset + ROWS].astype(np.float32)


def test_shift_measures_the_scroll():
    tall = _tall()
    for s in (0, 3, 40, 150, -60):
        a, b = _view(tall, 200), _view(tall, 200 + s)
        best, err, _ = video_cut.shift(a, b)
        assert best == s and err < 1e-3


def test_selector_keeps_rest_points_and_overlapping_images():
    tall = _tall()
    offsets = [0, 0, 0, 40, 80, 120, 160, 160, 160]           # a short scroll, then a pause
    offsets += list(range(200, 601, 40)) + [600, 600]          # a long scroll, then a pause
    sel, kept = video_cut.Selector(), []
    for o in offsets:
        if sel.feed(_view(tall, o)):
            kept.append(o)
    # The first pause, the second pause, every 70 % of a screen while scrolling (so images
    # overlap), the end of the long scroll; nothing new after it.
    assert kept == [0, 160, 360, 560, 600]
    assert sel.tail() is False


def test_selector_new_screen_and_tail():
    a, b = _tall(1), _tall(2)
    sel = video_cut.Selector()
    assert [sel.feed(_view(x, 0)) for x in (a, a, b, b)] == [False, True, False, True]
    sel = video_cut.Selector()
    for o in (0, 0, 30, 60, 90):                              # ends while scrolling
        sel.feed(_view(a, o))
    assert sel.tail() is True


def test_region_finds_the_scrolling_column():
    """A computer recording: a still photo on the left, the comments scrolling on the right
    (user's recording of 2026-12-23: only 2 images before 0.32.1, the scroll drowned out)."""
    rng = np.random.default_rng(3)
    photo = (rng.random((ROWS, 48)) * 255).astype(np.uint8)
    thread = (rng.random((ROWS * 6, 16)) * 255).astype(np.uint8)
    offsets = [0, 0, 0, 40, 80, 120, 160, 160, 160] + list(range(200, 601, 40)) + [600, 600]
    stack = np.stack([np.hstack([photo, thread[o:o + ROWS]]) for o in offsets])
    area = video_cut.region(stack)
    assert area[2] >= 46 and area[3] == 63 and area[0] == 0 and area[1] == ROWS - 1
    sel = video_cut.Selector()
    kept = [o for o, t in zip(offsets, stack, strict=True) if sel.feed(video_cut.crop(t, area))]
    assert kept == [0, 160, 360, 560, 600]
    # Whole-screen comparison would have missed it: the scroll is a quarter of the screen.
    whole = video_cut.Selector()
    assert sum(whole.feed(video_cut.crop(t, (0, ROWS - 1, 0, 63))) for t in stack) < len(kept)
    # Nothing moves: the whole frame.
    assert video_cut.region(np.stack([stack[0]] * 5)) == (0, ROWS - 1, 0, 63)


def test_frame_names_carry_the_capture_time():
    start = datetime(2026, 12, 22, 9, 15, 0, tzinfo=UTC)
    name = videos.frame_name(start, 42.6)
    assert name == "capture-video-0m42s-20261222-091542.jpg"
    assert dates.captured_at(name, datetime(2026, 12, 23, tzinfo=UTC), "Africa/Algiers") == \
        datetime(2026, 12, 22, 9, 15, 42, tzinfo=UTC)
    up = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    assert videos.start_time("Screen_Recording_20261223-093000.mp4", None, up, 60) == \
        datetime(2026, 12, 23, 8, 30, tzinfo=UTC)               # Algiers time in the name
    assert videos.start_time("rec.mp4", "2026-12-23T09:40:00.000000Z", up, 60) == \
        datetime(2026, 12, 23, 9, 40, tzinfo=UTC)
    assert videos.start_time("rec.mp4", "1904-01-01T00:00:00Z", up, 60) == \
        datetime(2026, 12, 23, 9, 59, tzinfo=UTC)               # no real date: upload − duration


# ---- end to end -----------------------------------------------------------------------------
W, H = 360, 640


def _page(seed=7, screens=4):
    """A tall, textured "thread" to scroll (blocks of grey, easy for the encoder)."""
    rng = np.random.default_rng(seed)
    blocks = rng.integers(30, 230, (H * screens // 16, W // 16), dtype=np.uint8)
    grey = np.kron(blocks, np.ones((16, 16), dtype=np.uint8))
    return np.repeat(grey[:, :, None], 3, axis=2)


def _video(offsets, fps=8) -> bytes:
    import av
    page, buf = _page(), io.BytesIO()
    with av.open(buf, "w", format="mp4") as c:
        st = c.add_stream("mpeg4", rate=fps)
        st.width, st.height, st.pix_fmt, st.bit_rate = W, H, "yuv420p", 6_000_000
        for i, o in enumerate(offsets):
            frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(page[o:o + H]), format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, fps)
            for p in st.encode(frame):
                c.mux(p)
        for p in st.encode():
            c.mux(p)
    return buf.getvalue()


def _desktop_video(fps=8) -> bytes:
    """A computer-screen recording: a still block on the left, a column scrolling on the right."""
    import av
    page, buf = _page(seed=9), io.BytesIO()
    left = np.full((H, 270, 3), 90, dtype=np.uint8)
    left[100:300, 40:230] = 200
    offsets = [0] * 12 + [400 * i // 8 for i in range(1, 9)] + [400] * 12 \
        + [400 + 900 * i // 12 for i in range(1, 13)] + [1300] * 12
    with av.open(buf, "w", format="mp4") as c:
        st = c.add_stream("mpeg4", rate=fps)
        st.width, st.height, st.pix_fmt, st.bit_rate = W, H, "yuv420p", 6_000_000
        for i, o in enumerate(offsets):
            img = np.ascontiguousarray(np.hstack([left, page[o:o + H, :90]]))
            frame = av.VideoFrame.from_ndarray(img, format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, fps)
            for p in st.encode(frame):
                c.mux(p)
        for p in st.encode():
            c.mux(p)
    return buf.getvalue()


def _scroll_video() -> bytes:
    rest = lambda o, n=12: [o] * n                                      # noqa: E731
    move = lambda a, b, n: [a + (b - a) * i // n for i in range(1, n + 1)]   # noqa: E731
    return _video(rest(0) + move(0, 400, 8) + rest(400) + move(400, 1300, 12) + rest(1300))


def _put(sc, vid, n, data):
    return sc.c.put(f"{S}/videos/{vid}/parts/{n}", content=data,
                    headers={**sc._h(), "content-type": "application/octet-stream"})


def _delete(sc, url):
    return sc.c.delete(url, headers=sc._h())


@pytest.fixture
def small_parts(monkeypatch):
    monkeypatch.setattr(get_settings(), "scanner_video_part_bytes", 40_000)


def test_video_cut_into_screenshots(client, small_parts):
    data = _scroll_video()
    sc = scanner_signup(client)
    sid = current(sc)
    r = sc.post(f"{S}/sessions/{sid}/videos",
                json={"filename": "Screen_Recording_20261201-093000.mp4", "size_bytes": len(data),
                      "mime_type": "video/mp4"})
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["status"] == "uploading" and v["part_bytes"] == 40_000
    total, part = v["parts_total"], v["part_bytes"]
    assert total == -(-len(data) // part) and total >= 2
    chunks = [data[i:i + part] for i in range(0, len(data), part)]

    # Parts can come in any order, twice; the last one is checked against the declared size.
    assert _put(sc, v["id"], 2, chunks[1]).status_code == 200
    r = sc.post(f"{S}/videos/{v['id']}/complete")
    assert r.status_code == 409 and r.json()["error"]["code"] == "video_parts_missing"
    assert _put(sc, v["id"], 1, chunks[0][:-1]).json()["error"]["code"] == "invalid_part_size"
    for n, chunk in enumerate(chunks, 1):
        assert _put(sc, v["id"], n, chunk).status_code == 200
    assert _put(sc, v["id"], total + 1, b"x").json()["error"]["code"] == "invalid_part"
    assert sc.get(f"{S}/videos/{v['id']}").json()["parts_received"] == list(range(1, total + 1))

    # Another agent sees nothing of it.
    other = scanner_signup(client)
    assert other.get(f"{S}/videos/{v['id']}").status_code == 404
    assert _put(other, v["id"], 1, chunks[0]).status_code == 404

    r = sc.post(f"{S}/videos/{v['id']}/complete")
    assert r.status_code == 200 and r.json()["status"] == "queued"
    drain()
    v = sc.get(f"{S}/videos/{v['id']}").json()
    assert v["status"] == "done", v
    assert 3 <= v["frames_added"] <= 6 and v["frames_truncated"] is False
    assert 4 < v["duration_seconds"] < 9
    items = sc.get(f"{S}/sessions/{sid}/items").json()
    assert len(items) == v["frames_added"]
    names = [i["file"]["original_filename"] for i in items]
    assert names[0] == "capture-video-0m00s-20261201-083000.jpg"     # Algiers 09:30 = 08:30 UTC
    assert all(n.startswith("capture-video-") for n in names)
    # The video itself is gone: only the images stay.
    storage = get_storage()
    acct = sc.get(f"{S}/auth/me").json()["account_id"]
    for n in range(1, total + 1):
        with pytest.raises(StorageError):
            storage.get(f"scanner/{acct}/{sid}/videos/{v['id']}/part-{n:05d}")
    assert [x["status"] for x in sc.get(f"{S}/sessions/{sid}/videos").json()] == ["done"]


def test_desktop_recording_keeps_the_scrolled_column(client, small_parts):
    data = _desktop_video()
    sc = scanner_signup(client)
    sid = current(sc)
    v = sc.post(f"{S}/sessions/{sid}/videos",
                json={"filename": "Enregistrement_2026-12-01_075110.mp4",
                      "size_bytes": len(data)}).json()
    part = v["part_bytes"]
    for n in range(1, v["parts_total"] + 1):
        assert _put(sc, v["id"], n, data[(n - 1) * part:n * part]).status_code == 200
    assert sc.post(f"{S}/videos/{v['id']}/complete").status_code == 200
    drain()
    v = sc.get(f"{S}/videos/{v['id']}").json()
    assert v["status"] == "done", v
    assert 3 <= v["frames_added"] <= 6, v


def test_video_refusals(client):
    sc = scanner_signup(client)
    sid = current(sc)
    url = f"{S}/sessions/{sid}/videos"
    r = sc.post(url, json={"filename": "film.avi", "size_bytes": 1000})
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_video"
    r = sc.post(url, json={"filename": "film.mp4", "size_bytes": 301 * 1024 * 1024})
    assert r.json()["error"]["code"] == "video_too_large"
    v = sc.post(url, json={"filename": "film.mp4", "size_bytes": 100}).json()
    r = _put(sc, v["id"], 1, b"%PDF-1.7" + b"\0" * 92)                # not a video
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_video"
    assert _delete(sc, f"{S}/videos/{v['id']}").status_code == 204
    assert sc.get(f"{S}/videos/{v['id']}").status_code == 404


def test_unreadable_video_fails_cleanly(client, small_parts):
    sc = scanner_signup(client)
    sid = current(sc)
    junk = b"\0\0\0\x18ftypmp42" + bytes(range(256)) * 300            # an MP4 header, then noise
    v = sc.post(f"{S}/sessions/{sid}/videos",
                json={"filename": "clip.mov", "size_bytes": len(junk)}).json()
    for n in range(1, v["parts_total"] + 1):
        chunk = junk[(n - 1) * v["part_bytes"]:n * v["part_bytes"]]
        assert _put(sc, v["id"], n, chunk).status_code == 200, n
    assert sc.post(f"{S}/videos/{v['id']}/complete").status_code == 200
    drain()
    v = sc.get(f"{S}/videos/{v['id']}").json()
    assert v["status"] == "failed" and v["error_code"] in ("unsupported_video", "corrupt_video",
                                                           "no_frames")
    assert sc.get(f"{S}/sessions/{sid}/items").json() == []


def test_stale_uploads_are_cleaned(client, owner_engine):
    from sqlalchemy import text
    sc = scanner_signup(client)
    sid = current(sc)
    v = sc.post(f"{S}/sessions/{sid}/videos",
                json={"filename": "a.mp4", "size_bytes": 100}).json()
    assert _put(sc, v["id"], 1, b"\0\0\0\x18ftypmp42" + b"\0" * 88).status_code == 200
    with owner_engine.begin() as c:
        c.execute(text("UPDATE scanner_video_uploads SET updated_at = now() - interval '2 days' "
                       "WHERE id = :i"), {"i": uuid.UUID(v["id"])})
    assert videos.cleanup() == 1
    assert sc.get(f"{S}/videos/{v['id']}").json()["status"] == "expired"
    assert [x["id"] for x in sc.get(f"{S}/sessions/{sid}/videos").json()] == []
