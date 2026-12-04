"""Render illustrations of the Health Coach UI with made-up example data.

These are drawings in Home Assistant's dark style, not captures of a real
instance, so no personal data is ever published. Run with
``python scripts/make_screenshots.py`` (needs rsvg-convert from librsvg).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"

BG = "#111111"
CARD = "#1c1c1c"
LINE = "#2e2e2e"
TEXT = "#e1e1e1"
MUTED = "#9b9b9b"
PRIMARY = "#03a9f4"
ACCENT = "#e02f5f"
FONT = "Noto Sans, Liberation Sans, DejaVu Sans, sans-serif"


def _wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        lines += textwrap.wrap(paragraph, width) or [""]
    return lines


def _svg(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" font-family="{FONT}">'
        f'<rect width="{width}" height="{height}" fill="{BG}"/>{body}</svg>'
    )


def _heart(x: float, y: float, scale: float) -> str:
    """The brand heart, drawn at (x, y) with the given scale of the 256 px icon."""
    return (
        f'<g transform="translate({x} {y}) scale({scale})">'
        f'<path d="M128 228C58 178 20 138 20 93C20 58 46 33 79 33C101 33 119 45 128 62'
        f'C137 45 155 33 177 33C210 33 236 58 236 93C236 138 198 178 128 228Z" '
        f'fill="{ACCENT}"/>'
        '<polyline points="34,130 86,130 106,84 138,178 160,114 176,130 222,130" fill="none" '
        'stroke="#fff" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/></g>'
    )


def report_card(title: str, text: str, body_line: str, footer: str, ai: bool = True) -> str:
    """A dashboard card showing a report, as in the README example."""
    width, pad = 860, 36
    lines = _wrap(text, 74)
    height = 150 + 28 * len(lines) + (70 if body_line else 20) + 20
    parts = [
        f'<rect x="16" y="16" width="{width - 32}" height="{height - 32}" rx="14" fill="{CARD}"/>',
        _heart(pad + 4, 40, 0.13),
        f'<text x="{pad + 56}" y="62" font-size="24" font-weight="600" fill="{TEXT}">{escape(title)}</text>',
        f'<line x1="{pad}" y1="88" x2="{width - pad}" y2="88" stroke="{LINE}"/>',
    ]
    y = 128
    for line in lines:
        parts.append(f'<text x="{pad}" y="{y}" font-size="19" fill="{TEXT}">{escape(line)}</text>')
        y += 28
    if body_line:
        y += 6
        parts.append(
            f'<rect x="{pad}" y="{y - 4}" width="{width - 2 * pad}" height="44" rx="8" fill="#262626"/>'
            f'<text x="{pad + 14}" y="{y + 24}" font-size="17" font-weight="600" fill="{TEXT}">'
            f"{escape(body_line)}</text>"
        )
        y += 56
    mode = "written by the local AI" if ai else "rule-based (no AI)"
    parts.append(
        f'<text x="{pad}" y="{height - 34}" font-size="14" fill="{MUTED}">'
        f"{escape(footer)}, {mode}. Example data.</text>"
    )
    return _svg(width, height, "".join(parts))


def setup_form() -> str:
    """The setup form with sensors pre-filled."""
    width, height, pad = 720, 1070, 40
    fields = [
        ("Sleep duration", "sensor.phone_sleep_duration"),
        ("Deep sleep", "sensor.phone_deep_sleep"),
        ("REM sleep", "sensor.phone_rem_sleep"),
        ("Resting heart rate", "sensor.phone_resting_heart_rate"),
        ("Heart rate variability (HRV)", "sensor.phone_heart_rate_variability"),
        ("Weight", "sensor.phone_weight"),
        ("Steps (daily total)", "sensor.phone_health_steps"),
        ("Distance (daily total)", "sensor.phone_walking_running_distance"),
        ("AI Task entity (optional)", "ai_task.local_model"),
        ("Height", "182"),
    ]
    intro = (
        "Choose the sensors that hold your health data. Apple Health (Companion app), "
        "Android Health Connect, the Google Health integration and others all work, in "
        "any unit. Pick only what you have. An AI Task entity is optional."
    )
    parts = [
        f'<rect x="20" y="20" width="{width - 40}" height="{height - 40}" rx="20" fill="{CARD}"/>',
        f'<text x="{pad}" y="86" font-size="26" font-weight="600" fill="{TEXT}">Health Coach</text>',
    ]
    y = 124
    for line in _wrap(intro, 62):
        parts.append(f'<text x="{pad}" y="{y}" font-size="16" fill="{MUTED}">{escape(line)}</text>')
        y += 24
    y += 14
    for label, value in fields:
        parts.append(
            f'<text x="{pad}" y="{y}" font-size="14" fill="{MUTED}">{escape(label)}</text>'
            f'<rect x="{pad}" y="{y + 8}" width="{width - 2 * pad}" height="46" rx="8" '
            f'fill="#262626" stroke="{LINE}"/>'
            f'<text x="{pad + 16}" y="{y + 38}" font-size="17" fill="{TEXT}">{escape(value)}</text>'
            f'<text x="{width - pad - 28}" y="{y + 38}" font-size="18" fill="{MUTED}">&#215;</text>'
        )
        y += 72
    parts.append(
        f'<rect x="{width - pad - 130}" y="{y + 4}" width="130" height="44" rx="22" fill="{PRIMARY}"/>'
        f'<text x="{width - pad - 65}" y="{y + 33}" font-size="17" font-weight="600" '
        'text-anchor="middle" fill="#00131c">Submit</text>'
    )
    return _svg(width, height, "".join(parts))


def options_menu() -> str:
    """The options menu."""
    width, height, pad = 720, 430, 40
    items = [
        ("Choose health sensors", "Add, change or remove the sensors Health Coach uses"),
        ("Reports and schedule", "Sleep report after waking up, day report, weekly report"),
        ("AI, notifications and height", "Leave the AI empty for rule-based reports"),
    ]
    parts = [
        f'<rect x="20" y="20" width="{width - 40}" height="{height - 40}" rx="20" fill="{CARD}"/>',
        f'<text x="{pad}" y="86" font-size="26" font-weight="600" fill="{TEXT}">Health Coach options</text>',
    ]
    y = 124
    for title, subtitle in items:
        parts.append(
            f'<rect x="{pad}" y="{y}" width="{width - 2 * pad}" height="76" rx="10" fill="#262626"/>'
            f'<text x="{pad + 20}" y="{y + 33}" font-size="19" font-weight="600" fill="{TEXT}">{escape(title)}</text>'
            f'<text x="{pad + 20}" y="{y + 58}" font-size="14" fill="{MUTED}">{escape(subtitle)}</text>'
            f'<text x="{width - pad - 34}" y="{y + 46}" font-size="26" fill="{MUTED}">&#8250;</text>'
        )
        y += 92
    return _svg(width, height, "".join(parts))


SLEEP_TEXT = (
    "You slept 7 hours 27 minutes, right in the healthy range, but deep sleep was very low "
    "at just 6 minutes. Your resting heart rate is 8 beats above your usual and HRV is well "
    "below baseline, so recovery looks reduced. With only four days of history, treat today's "
    "weight as your starting baseline. Keep training light today, wind down early tonight and "
    "drink water through the day. If these signs persist, it is worth checking in with a "
    "doctor. This is not medical advice."
)
DAY_TEXT = (
    "You walked 11,200 steps today, well above your usual 7,000, and trained for 52 minutes, "
    "a solid session. Resting heart rate and HRV are in their normal range, so you recovered "
    "well from yesterday. This evening, keep things calm and hydrate, aim for an earlier night "
    "to bring deep sleep back, and go easier tomorrow if you wake up tired."
)
PLAIN_TEXT = (
    "Sleep length: 7 h 27 min = in the healthy 7-9 h range\n"
    "Deep sleep: 6 min = 1% of sleep = VERY LOW (healthy is about 13-23%)\n"
    "Resting heart rate: 86 bpm vs 78.0 baseline = ELEVATED by 8 bpm\n"
    "HRV: 29 ms vs 48.4 baseline = LOW (under 80% of baseline)\n"
    "Weight: 78.7 kg (BMI 23.8 = healthy range); DOWN (-0.5 kg) vs 7-day average\n"
    "\nWhat to do:\n"
    "- Deep sleep was very low: keep a regular bedtime, a cool dark room, and avoid "
    "screens and alcohol before bed.\n"
    "- HRV is below your baseline: favour recovery over intensity.\n"
    "\nIf this persists, it is worth checking in with a doctor."
)

IMAGES = {
    "sleep-report": report_card(
        "Sleep report",
        SLEEP_TEXT,
        "Weight 78.7 kg (-0.5 vs 7-day avg 79.2) · Body fat 22.9% · Lean mass 60.8 kg · BMI 23.8",
        "Sleep report at 07:42",
    ),
    "day-report": report_card("Day report", DAY_TEXT, "", "Day report at 21:30"),
    "report-without-ai": report_card(
        "Sleep report", PLAIN_TEXT, "", "Sleep report at 07:42", ai=False
    ),
    "setup": setup_form(),
    "options-menu": options_menu(),
}


def main() -> int:
    """Write each SVG and render it to a PNG."""
    renderer = shutil.which("rsvg-convert")
    if renderer is None:
        print("rsvg-convert (librsvg) is required", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    for name, svg in IMAGES.items():
        source = OUT / f"{name}.svg"
        source.write_text(svg, encoding="utf-8")
        target = OUT / f"{name}.png"
        subprocess.run([renderer, "-o", str(target), str(source)], check=True)
        print("Wrote", target.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
