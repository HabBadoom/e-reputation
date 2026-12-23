"""Cut a screen recording into still images (child process of `app.scanner.videos`).

    python -m app.scanner.video_cut <video file> <output folder> <max seconds> <max frames> <fps>

Prints one JSON object on stdout: {"duration", "creation_time", "frames": [{"t", "file"}],
"truncated"} or {"error": code}. Run by the worker with CPU-time and memory limits, since the
video comes from an agent's phone and is decoded by FFmpeg (through PyAV).

Which images are kept — a screen recording is mostly someone scrolling a thread:
  * the video is sampled a few times a second; each sample is reduced to a 32 × 256 grey
    thumbnail, and its vertical shift from the previous sample is measured (best match of
    rows), which tells *at rest*, *scrolling by n rows* or *new screen*;
  * an image is kept when the screen comes to rest on new content (scrolled ≥ 15 % of a
    screen since the last image kept, or a new screen), which gives sharp images;
  * while scrolling without a pause, an image is kept every 70 % of a screen, so consecutive
    images always overlap and no comment is skipped (repeated comments are linked later by
    the extraction);
  * the last image is kept when it shows anything new.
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
        return not self.kept_any or self.moved is None or abs(self.moved) >= NEW_AT_REST * ROWS

    def _kept(self) -> bool:
        self.moved, self.kept_any = 0.0, True
        return True


def cut(path: str, out_dir: str, max_seconds: float, max_frames: int, fps: float) -> dict:
    import av

    out = Path(out_dir)
    try:
        container = av.open(path, metadata_errors="ignore")
    except (av.FFmpegError, OSError, UnicodeDecodeError):
        return {"error": "unsupported_video"}
    with container:
        streams = container.streams.video
        if not streams:
            return {"error": "unsupported_video"}
        stream = streams[0]
        stream.thread_type = "AUTO"
        stream.codec_context.thread_count = 2
        duration = None
        if container.duration:
            duration = container.duration / 1_000_000
        elif stream.duration and stream.time_base:
            duration = float(stream.duration * stream.time_base)
        if duration is not None and duration > max_seconds + 1:
            return {"error": "video_too_long", "duration": duration}
        creation = (container.metadata or {}).get("creation_time") or \
            (stream.metadata or {}).get("creation_time")
        sel, frames, truncated = Selector(), [], False
        step, next_t, last = 1.0 / fps, 0.0, None
        try:
            for frame in container.decode(stream):
                if frame.time is None:
                    continue
                t = float(frame.time)
                if t > max_seconds + 1:
                    truncated = True
                    break
                if t + 1e-6 < next_t:
                    continue
                next_t = t + step
                thumb = frame.reformat(width=COLS, height=ROWS, format="gray") \
                    .to_ndarray().astype(np.float32)
                last = (t, frame)
                if sel.feed(thumb):
                    if len(frames) >= max_frames:
                        truncated = True
                        break
                    frames.append(_save(out, t, frame))
                    last = None
        except (av.FFmpegError, OSError, MemoryError):
            if not frames:
                return {"error": "corrupt_video"}
            truncated = True
        if last is not None and not truncated and sel.tail() and len(frames) < max_frames:
            frames.append(_save(out, *last))
        if duration is None and last is not None:
            duration = last[0]
    if not frames:
        return {"error": "no_frames"}
    return {"duration": duration, "creation_time": creation, "frames": frames,
            "truncated": truncated}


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
