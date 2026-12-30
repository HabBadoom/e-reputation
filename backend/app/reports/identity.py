"""AynPulse identity of the PDF reports: colours of the interface (frontend globals.css),
fonts, logo and page footer. Everything is inline: the pages printed here load nothing."""

from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path

INK, SOFT, MUTE, LINE, SUNK = "#0b1220", "#3b4658", "#596475", "#dde3ea", "#f4f6f9"
BRAND, VOLT, NAV_TEXT = "#037844", "#b6ff3b", "#a8b3c4"

# "Ayn" and "Pulse" in Space Grotesk Bold, as outlines (100 units per em, baseline at 80): the
# same drawing everywhere, page footers included, where web fonts are not available.
_AYN = (
    "M1.8 80 20.2 10H43.2L61.6 80H48L44.2 64.6H19.2L15.4 80ZM22.3 52.4H41.1L32.6 "
    "18.3H30.8ZM73.3 100V89H100.3Q103.1 89 103.1 86V73.5H101.3Q100.1 76 96.8 78.4Q93.5 80.8 "
    "86.8 80.8Q81 80.8 76.7 78.2Q72.3 75.5 69.9 70.8Q67.5 66.1 67.5 60V30.4H80.1V59Q80.1 "
    "64.6 82.9 67.4Q85.6 70.2 90.7 70.2Q96.5 70.2 99.7 66.3Q102.9 62.5 102.9 "
    "55.6V30.4H115.5V88.8Q115.5 93.9 112.5 97Q109.5 100 104.5 100ZM127 "
    "80V30.4H139.4V36.9H141.2Q142.4 34.3 145.7 31.9Q149 29.6 155.7 29.6Q161.5 29.6 165.8 "
    "32.2Q170.2 34.9 172.6 39.5Q175 44.2 175 50.4V80H162.4V51.4Q162.4 45.8 159.7 43Q156.9 "
    "40.2 151.8 40.2Q146 40.2 142.8 44Q139.6 47.9 139.6 54.8V80Z")
_PULSE = (
    "M185.7 80V10H214.5Q221.1 10 226.1 12.6Q231.2 15.3 234.1 20.1Q236.9 24.9 236.9 "
    "31.5V32.9Q236.9 39.4 233.9 44.2Q231 49.1 225.9 51.8Q220.9 54.4 214.5 "
    "54.4H198.9V80ZM198.9 42.4H213.2Q217.9 42.4 220.8 39.8Q223.7 37.2 223.7 32.7V31.7Q223.7 "
    "27.2 220.8 24.6Q217.9 22 213.2 22H198.9ZM262.9 80.8Q257.1 80.8 252.8 78.2Q248.4 75.5 "
    "246 70.8Q243.6 66.1 243.6 60V30.4H256.2V59Q256.2 64.6 258.9 67.4Q261.7 70.2 266.8 "
    "70.2Q272.6 70.2 275.8 66.3Q279 62.5 279 55.6V30.4H291.6V80H279.2V73.5H277.4Q276.2 76 "
    "272.9 78.4Q269.6 80.8 262.9 80.8ZM303.1 80V10H315.7V80ZM347.8 81.4Q338.1 81.4 331.9 "
    "77.2Q325.7 73 324.4 65.2L336 62.2Q337 67.4 340.3 69.4Q343.5 71.4 347.8 71.4Q352.2 71.4 "
    "354.3 69.8Q356.4 68.3 356.4 66Q356.4 63.7 354.4 62.5Q352.4 61.2 348 60.4L345.2 59.9Q340 "
    "58.9 335.7 57.1Q331.4 55.4 328.8 52.3Q326.2 49.2 326.2 44.3Q326.2 36.9 331.6 33Q337 29 "
    "345.8 29Q354.1 29 359.6 32.7Q365.1 36.4 366.8 42.4L355.1 46Q354.3 42.2 351.9 40.6Q349.4 "
    "39 345.8 39Q342.2 39 340.3 40.2Q338.4 41.5 338.4 43.7Q338.4 46.1 340.4 47.2Q342.4 48.4 "
    "345.8 49L348.6 49.5Q354.2 50.5 358.8 52.1Q363.3 53.8 366 56.8Q368.6 59.9 368.6 "
    "65.1Q368.6 72.9 363 77.2Q357.3 81.4 347.8 81.4ZM399.7 81.4Q392.3 81.4 386.6 78.2Q381 "
    "75.1 377.9 69.3Q374.7 63.6 374.7 55.8V54.6Q374.7 46.8 377.8 41Q380.9 35.3 386.5 "
    "32.1Q392.1 29 399.5 29Q406.8 29 412.2 32.2Q417.6 35.5 420.6 41.2Q423.6 47 423.6 "
    "54.6V58.9H387.5Q387.7 64 391.3 67.2Q394.9 70.4 400.1 70.4Q405.4 70.4 407.9 68.1Q410.4 "
    "65.8 411.7 63L422 68.4Q420.6 71 418 74Q415.3 77.1 410.9 79.2Q406.5 81.4 399.7 "
    "81.4ZM387.6 49.5H410.8Q410.4 45.2 407.4 42.6Q404.3 40 399.4 40Q394.3 40 391.3 "
    "42.6Q388.3 45.2 387.6 49.5Z")


def logo(height: int, on_dark: bool = True) -> str:
    """The wordmark. The fluo green only reads on the navy; on white it becomes emerald."""
    ayn, pulse = ("#ffffff", VOLT) if on_dark else (INK, BRAND)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 516 104" height="{height}" '
            f'width="{round(height * 516 / 104)}" role="img" aria-label="AynPulse">'
            f'<circle cx="27" cy="52" r="26" fill="{pulse}"/><g transform="translate(86 0)">'
            f'<path fill="{ayn}" d="{_AYN}"/><path fill="{pulse}" d="{_PULSE}"/></g></svg>')


def footer(text: str = "") -> str:
    """Footer of every page (Chromium's footer template: inline styles only)."""
    return (f'<div style="width:100%;margin:0 10mm;padding-top:4px;border-top:1px solid {LINE};'
            f'display:flex;align-items:center;justify-content:space-between;direction:ltr;'
            f'font-family:sans-serif;font-size:8px;color:{MUTE};-webkit-print-color-adjust:exact">'
            f'{logo(11, on_dark=False)}<span dir="auto">{escape(text)}</span>'
            '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span>'
            '</div>')


_FACES = (("Plex", 400, "IBMPlexSans-Regular"), ("Plex", 600, "IBMPlexSans-SemiBold"),
          ("Plex Arabic", 400, "IBMPlexSansArabic-Regular"),
          ("Plex Arabic", 600, "IBMPlexSansArabic-SemiBold"),
          ("Grotesk", 700, "SpaceGrotesk-Bold"))


@lru_cache
def font_faces() -> str:
    """The fonts of the interface (SIL Open Font License, see fonts/), embedded."""
    here = Path(__file__).parent / "fonts"
    return "".join(
        f'@font-face{{font-family:"{family}";font-weight:{weight};src:url(data:font/woff2;base64,'
        f'{b64encode((here / f"{name}.woff2").read_bytes()).decode()}) format("woff2")}}'
        for family, weight, name in _FACES)
