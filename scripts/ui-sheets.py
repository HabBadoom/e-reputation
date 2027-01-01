"""Prints the screenshots of the interface check as a few base64 contact sheets (CI log).

Each sheet shows one language, theme and size; decode the lines "SHEET <name> <n> <data>"."""
import base64
import io
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image

groups: dict[str, list[Path]] = defaultdict(list)
for f in sorted(Path(sys.argv[1]).glob("*.jpg")):
    who, rest = f.stem.split("-", 1)
    groups[f"{who}-" + "-".join(rest.rsplit("-", 3)[1:])].append(f)
KEEP = {"fr-light-desktop", "ar-dark-phone", "ar-light-desktop", "fr-dark-phone", "en-dark-desktop"}
for name, files in groups.items():
    if name.split("-", 1)[1] not in KEEP:
        continue
    phone = name.endswith("phone")
    w, h, cols = (260, 900, 6) if phone else (640, 860, 3)
    for part in range(0, len(files), cols * 2):
        chunk = files[part:part + cols * 2]
        sheet = Image.new("RGB", (w * cols, h * ((len(chunk) + cols - 1) // cols)), "grey")
        for i, f in enumerate(chunk):
            im = Image.open(f)
            im = im.resize((w - 6, int(im.height * (w - 6) / im.width)))
            # The story chain is in the second half of the Crisis tab.
            top = max(0, im.height - h - 420) if "crisis" in f.stem else 0
            im = im.crop((0, top, w - 6, top + h - 6))
            sheet.paste(im, (w * (i % cols), h * (i // cols)))
        buf = io.BytesIO()
        sheet.save(buf, "JPEG", quality=55)
        data = base64.b64encode(buf.getvalue()).decode()
        print(f"FILES {name}.{part} {' '.join(f.stem for f in chunk)}")
        for n in range(0, len(data), 20000):
            print(f"SHEET {name}.{part} {n // 20000} {data[n:n + 20000]}")
