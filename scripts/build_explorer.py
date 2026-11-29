#!/usr/bin/env python
"""Build the scenario browser and its JSON, or check the committed file.

Usage::

    python scripts/build_explorer.py            # write reports/*.html|json
    python scripts/build_explorer.py --check    # offline contract check (CI)
"""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pokervoi.explorer import build_explorer_files, check_html  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    if args.check:
        problems = check_html(args.out / "scenario-browser.html")
        if problems:
            print("scenario-browser.html FAILED:", *problems, sep="\n  ")
            return 1
        print("scenario-browser.html OK")
        return 0
    json_path, html_path = build_explorer_files(args.out)
    size = html_path.stat().st_size
    print(f"wrote {json_path} and {html_path} ({size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
