"""Cut a screen recording into still images (child process of `app.scanner.videos`).

    python -m app.scanner.video_cut <video file> <output folder> <max seconds> <max frames> <fps>

Prints one JSON object on stdout: {"duration", "creation_time", "frames": [{"t", "file"}],
"truncated"} or {"error": code}. Run by the worker with CPU-time and memory limits, since the
video comes from an agent's phone and is decoded by FFmpeg (through PyAV).

Which images are kept — a screen recording is mostly someone scrolling a thread:
  * a first pass samples the video a few times a second as small grey thumbnails and finds
    the **area that scrolls**: on a computer it is often one column (the comments next to a
    post's photo), which would be drowned out if the whole screen were compared;
  * that area of each sample is reduced to 32 × 256, and its vertical shift from the
    previous sample is measured (best match of rows), which tells *at rest*, *scrolling by n
    rows* or *new screen*;
  * an image is kept when the screen comes to rest on new content (scrolled ≥ 15 % of a
    screen since the last image kept, or a new screen), which gives sharp images;
  * while scrolling without a pause, an image is kept every 70 % of a screen, so consecutive
    images always overlap and no comment is skipped (repeated comments are linked later by
    the extraction);
  * the last image is kept when it shows anything new (≥ 5 % of the area scrolled);
  * a second pass decodes the video again and saves the full screen of the samples kept.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROWS, COLS = 256, 32
STILL = 3.0          # mean grey-level change between two samples: the screen is at rest
MATCH = 8.0          # mean change after the best shift: the screen scrolled (else: new screen)
MAX_SHIFT = 192      # rows of 256: beyond, too little overlap to tell a scroll
NEW_AT_REST = 0.15   # share of a screen scrolled since the last kept image, when at rest
NEW_MOVING = 0.70    # share of a screen scrolled since the last kept image, while scrolling
NEW_AT_END = 0.05    # share of a screen scrolled after the last kept image: keep the last one
SCAN_COLS = 64       # width of the first-pass thumbnails (the height is ROWS)


def _err(a: np.ndarray, b: np.ndarray, s: int) -> float:
    """Mean absolute difference when b is a scrolled by s rows (content moved up by s)."""
    if s >= 0:
        x, y = a[s:], b[:ROWS - s]
    else:
        x, y = a[:ROWS + s], b[-s:]
    return float(np.abs(x - y).mean())


def shift(a: np.ndarray, b: np.ndarray) -> tuple[int, float, float]:
    """(best shift in rows, error at that shift, error without shift) from thumbnail a to b.
    Coarse search on 4-row blocks, then refined around the best."""
    zero = _err(a, b, 0)
    if zero <= STILL:
        return 0, zero, zero
    ca = a.reshape(ROWS // 4, 4, COLS).mean(axis=1)
    cb = b.reshape(ROWS // 4, 4, COLS).mean(axis=1)
    n = ROWS // 4
    best_c, best_e = 0, float("inf")
    for s in range(-MAX_SHIFT // 4, MAX_SHIFT // 4 + 1):
        x, y = (ca[s:], cb[:n - s]) if s >= 0 else (ca[:n + s], cb[-s:])
        e = float(np.abs(x - y).mean())
        if e < best_e:
            best_c, best_e = s, e
    best, err = 0, float("inf")
    for s in range(best_c * 4 - 4, best_c * 4 + 5):
        if -MAX_SHIFT <= s <= MAX_SHIFT:
            e = _err(a, b, s)
            if e < err:
                best, err = s, e
    return best, err, zero


@dataclass
class Selector:
    """Feed (time, thumbnail) samples in order; `keep` says whether to keep that sample."""
    prev: np.ndarray | None = None
    moved: float | None = 0.0          # rows scrolled since the last kept image; None = new
    kept_any: bool = False
    seen: int = 0

    def feed(self, thumb: np.ndarray) -> bool:
        self.seen += 1
        if self.prev is None:
            self.prev, self.moved = thumb, None
            return False
        s, err, zero = shift(self.prev, thumb)
        self.prev = thumb
        at_rest = zero <= STILL
        if not at_rest:
            if err <= MATCH and self.moved is not None:
                self.moved += s
            else:
                self.moved = None
        if at_rest and (self.moved is None or abs(self.moved) >= NEW_AT_REST * ROWS):
            return self._kept()
        if not at_rest and self.moved is not None and abs(self.moved) >= NEW_MOVING * ROWS:
            return self._kept()
        return False

    def tail(self) -> bool:
        """Keep the very last sample? (anything new since the last kept image)."""
        if self.seen == 0:
            return False
        return not self.kept_any or self.moved is None or abs(self.moved) >= NEW_AT_END * ROWS

    def _kept(self) -> bool:
        self.moved, self.kept_any = 0.0, True
        return True


def region(thumbs: np.ndarray) -> tuple[int, int, int, int]:
    """(first row, last row, first column, last column) of the area that changes, in
    first-pass thumbnail coordinates: the widest run of active columns (one quiet column
    allowed inside), then the rows active within it. The whole frame when nothing moves."""
    n, rows, cols = thumbs.shape
    if n < 2:
        return 0, rows - 1, 0, cols - 1
    activity = np.abs(np.diff(thumbs.astype(np.float32), axis=0)).mean(axis=0)
    per_col = activity.mean(axis=0)
    if per_col.max() < 0.5:
        return 0, rows - 1, 0, cols - 1
    active = per_col >= max(0.5, 0.25 * per_col.max())
    runs, start, last, gap = [], None, 0, 0
    for i, on in enumerate(active):
        if on:
            start = i if start is None else start
            last, gap = i, 0
        elif start is not None:
            gap += 1
            if gap > 1:
                runs.append((start, last))
                start, gap = None, 0
    if start is not None:
        runs.append((start, last))
    c0, c1 = max(runs, key=lambda r: (r[1] - r[0], per_col[r[0]:r[1] + 1].sum()))
    if c1 - c0 < 3:                                   # too narrow to read a scroll: widen
        c0, c1 = max(0, c0 - 2), min(cols - 1, c1 + 2)
    per_row = activity[:, c0:c1 + 1].mean(axis=1)
    hot = np.nonzero(per_row >= max(0.5, 0.25 * per_row.max()))[0]
    r0, r1 = (int(hot[0]), int(hot[-1])) if len(hot) else (0, rows - 1)
    if r1 - r0 < rows // 4:                           # a sliver: use the full height
        r0, r1 = 0, rows - 1
    return r0, r1, int(c0), int(c1)


def crop(thumb: np.ndarray, area: tuple[int, int, int, int]) -> np.ndarray:
    """The area of a first-pass thumbnail, resampled to ROWS × COLS for `shift`."""
    r0, r1, c0, c1 = area
    ri = np.linspace(r0, r1, ROWS).round().astype(int)
    ci = np.linspace(c0, c1, COLS).round().astype(int)
    return thumb[ri][:, ci].astype(np.float32)


class _TooLong(Exception):
    pass


def _samples(path: str, max_seconds: float, fps: float):  # noqa: ANN202 — generator
    """(index, time, frame) of the samples: one every 1/fps second, up to max_seconds."""
    import av

    with av.open(path) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        stream.codec_context.thread_count = 2
        step, next_t, i = 1.0 / fps, 0.0, 0
        for frame in container.decode(stream):
            if frame.time is None:
                continue
            t = float(frame.time)
            if t > max_seconds + 1:
                raise _TooLong
            if t + 1e-6 < next_t:
                continue
            next_t = t + step
            yield i, t, frame
            i += 1


def cut(path: str, out_dir: str, max_seconds: float, max_frames: int, fps: float) -> dict:
    import av

    out = Path(out_dir)
    try:
        with av.open(path) as container:
            if not container.streams.video:
                return {"error": "unsupported_video"}
            stream = container.streams.video[0]
            duration = None
            if container.duration:
                duration = container.duration / 1_000_000
            elif stream.duration and stream.time_base:
                duration = float(stream.duration * stream.time_base)
            creation = (container.metadata or {}).get("creation_time") or \
                (stream.metadata or {}).get("creation_time")
    except (av.FFmpegError, OSError, UnicodeDecodeError, IndexError):
        return {"error": "unsupported_video"}
    if duration is not None and duration > max_seconds + 1:
        return {"error": "video_too_long", "duration": duration}

    # Pass 1: small thumbnails of every sample.
    thumbs, times, truncated = [], [], False
    try:
        for _, t, frame in _samples(path, max_seconds, fps):
            thumbs.append(frame.reformat(width=SCAN_COLS, height=ROWS, format="gray")
                          .to_ndarray())
            times.append(t)
    except _TooLong:
        truncated = True
    except (av.FFmpegError, OSError, MemoryError):
        if not thumbs:
            return {"error": "corrupt_video"}
        truncated = True
    if not thumbs:
        return {"error": "no_frames"}
    stack = np.stack(thumbs)
    area = region(stack)

    # Which samples to keep.
    sel, keep = Selector(), []
    for i in range(len(stack)):
        if sel.feed(crop(stack[i], area)):
            keep.append(i)
    if sel.tail() and (not keep or keep[-1] != len(stack) - 1):
        keep.append(len(stack) - 1)
    if len(keep) > max_frames:
        keep, truncated = keep[:max_frames], True
    del stack, thumbs

    # Pass 2: the full screen of the samples kept.
    wanted, frames = set(keep), []
    try:
        for i, t, frame in _samples(path, max_seconds, fps):
            if i in wanted:
                frames.append(_save(out, t, frame))
                if len(frames) == len(wanted):
                    break
    except (_TooLong, av.FFmpegError, OSError, MemoryError):
        truncated = True
    if not frames:
        return {"error": "no_frames"}
    if duration is None:
        duration = times[-1]
    return {"duration": duration, "creation_time": creation, "frames": frames,
            "truncated": truncated, "area": list(area)}


def _save(out: Path, t: float, frame) -> dict:  # noqa: ANN001 — av.VideoFrame
    name = f"frame-{int(t * 1000):08d}.jpg"
    frame.to_image().convert("RGB").save(out / name, "JPEG", quality=95)
    return {"t": round(t, 3), "file": name}


def main(argv: list[str]) -> int:
    path, out_dir, max_seconds, max_frames, fps = argv
    try:
        res = cut(path, out_dir, float(max_seconds), int(max_frames), float(fps))
    except MemoryError:
        res = {"error": "video_too_large"}
    sys.stdout.write(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
