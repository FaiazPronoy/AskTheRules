"""Fail if any tracked or staged text file contains an en dash or em dash.

.venv\\Scripts\\python scripts\\check_dashes.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAD = {chr(0x2013): "en dash", chr(0x2014): "em dash", chr(0x2015): "horizontal bar"}
SKIP_SUFFIXES = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".onnx",
    ".db",
}


def files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [ROOT / line for line in out.splitlines() if line]


def main() -> int:
    problems = 0
    for path in files():
        if path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for ch, name in BAD.items():
                if ch in line:
                    problems += 1
                    print(f"{path.relative_to(ROOT)}:{lineno}: {name}")
    if problems:
        print(f"dash check failed: {problems} line(s)")
        return 1
    print("dash check clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
