#!/usr/bin/env python3
"""rebake_template.py - rebuild assets/asm-template.html from the editable
assets/asm-skeleton.html. The report shell is unbranded: the masthead and footer
use the {{ORG_NAME}} placeholder instead of embedded logos, so rebaking is just a
normalized copy of the skeleton. Add your own logo in the skeleton if you want one.
Python 3 stdlib only; any OS.

Usage (from the skill folder):
    python3 scripts/rebake_template.py            # uses ./assets next to this script
    python3 scripts/rebake_template.py --assets <dir>
"""
import argparse
import pathlib


def main():
    default = pathlib.Path(__file__).resolve().parent.parent / "assets"
    ap = argparse.ArgumentParser(description="Rebuild the ASM report template from the skeleton")
    ap.add_argument("--assets", default=str(default), help="assets directory")
    a = ap.parse_args()
    d = pathlib.Path(a.assets)

    tpl = (d / "asm-skeleton.html").read_text(encoding="utf-8-sig")
    out = d / "asm-template.html"
    out.write_text(tpl, encoding="utf-8", newline="")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
