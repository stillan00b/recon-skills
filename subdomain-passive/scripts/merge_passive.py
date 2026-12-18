#!/usr/bin/env python3
"""Merge per-engine passive subdomain files and report each engine's unique contribution.

Usage: python scripts/merge_passive.py <target> <outdir> [extra_engine ...]

Reads <outdir>/<target>-<engine>.txt for engines subfinder, github, gitlab, crt,
assetfinder, chaos, amass plus any extra engine names given (missing files are skipped), normalises names
(trim, lowercase, strip "*." and trailing dot, keep only <target> and its
subdomains), writes <outdir>/<target>-passive-all.txt and prints a per-engine
table: total names and names found ONLY by that engine.
Stdlib only; works on Linux, macOS and Windows.
"""
import os
import sys

ENGINES = ["subfinder", "github", "gitlab", "crt", "assetfinder", "chaos", "amass"]


def load(path: str, target: str) -> set:
    names = set()
    with open(path, "rb") as fh:
        raw = fh.read()
    # Windows PowerShell 5.1 '>' redirection writes UTF-16 LE with BOM
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    for line in text.splitlines():
        # amass may emit extra columns; take the first token
        tok = line.strip().split()
        if not tok:
            continue
        host = tok[0].lower().rstrip(".")
        if host.startswith("*."):
            host = host[2:]
        if host == target or host.endswith("." + target):
            names.add(host)
    return names


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    target = sys.argv[1].strip().lower().rstrip(".")
    outdir = sys.argv[2]

    sets = {}
    for eng in ENGINES + [e for e in sys.argv[3:] if e not in ENGINES]:
        path = os.path.join(outdir, f"{target}-{eng}.txt")
        if os.path.isfile(path):
            sets[eng] = load(path, target)
        else:
            print(f"{eng:<12} not run (no {os.path.basename(path)})")

    merged = set().union(*sets.values()) if sets else set()
    out_path = os.path.join(outdir, f"{target}-passive-all.txt")
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sorted(merged)) + ("\n" if merged else ""))

    for eng, names in sets.items():
        others = set().union(*(s for k, s in sets.items() if k != eng)) if len(sets) > 1 else set()
        print(f"{eng:<12} total {len(names):<6} unique-only {len(names - others)}")
    print(f"{'TOTAL':<12} unique {len(merged)} -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
