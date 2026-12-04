"""Render the brand images from their SVG sources with rsvg-convert (librsvg).

Usage: python scripts/make_icon.py

Writes:
  custom_components/health_coach/brand/icon.png      256x256
  custom_components/health_coach/brand/icon@2x.png   512x512
  docs/brand/social-preview.png                      1280x640 (GitHub social
      preview: upload it under Settings > General > Social preview)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "custom_components/health_coach/brand"
DOCS = ROOT / "docs/brand"

JOBS = (
    (DOCS / "icon.svg", BRAND / "icon.png", 256, 256),
    (DOCS / "icon.svg", BRAND / "icon@2x.png", 512, 512),
    (DOCS / "social-preview.svg", DOCS / "social-preview.png", 1280, 640),
)


def main() -> int:
    """Render every image."""
    renderer = shutil.which("rsvg-convert")
    if renderer is None:
        print("rsvg-convert (librsvg) is required", file=sys.stderr)
        return 1
    BRAND.mkdir(parents=True, exist_ok=True)
    for source, target, width, height in JOBS:
        subprocess.run(
            [renderer, "-w", str(width), "-h", str(height), "-o", str(target), str(source)],
            check=True,
        )
        print("Wrote", target.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
