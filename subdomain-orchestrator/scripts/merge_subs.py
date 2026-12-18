#!/usr/bin/env python3
"""Merge subdomain lists from the enumeration phases into one de-duplicated file.

Usage:
    python scripts/merge_subs.py --target <apex> --outdir recon/<project>/subs/<apex>
    python scripts/merge_subs.py --target <apex> --outdir <outdir> --inputs <file1> <file2>

Default inputs (relative to --outdir; missing files are skipped and reported):
    <apex>-passive-all.txt, <apex>-brute.txt, <apex>-permutations.txt

Input may be UTF-8 (with or without BOM) or UTF-16 (BOM), LF or CRLF.
Each line is lower-cased, stripped of whitespace, URL scheme, port, path,
trailing dot and leading "*." wildcard; only the apex itself or names ending
in ".<apex>" are kept. Writes <outdir>/<apex>-all-subdomains.txt (UTF-8, no
BOM, LF) and prints per-file and total counts (also as JSON with --json).
Python 3 stdlib only; no network access.
"""
import argparse
import json
import os
import sys

DEFAULT_SUFFIXES = ["-passive-all.txt", "-brute.txt", "-permutations.txt"]


def read_lines(path):
    """Return the lines of a text file, decoding UTF-16 (BOM) or UTF-8 (+/- BOM)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    return text.splitlines()


def normalise(line):
    s = line.strip().lower()
    if not s or s.startswith("#"):
        return ""
    # dnsx/httpx style output may carry extra columns: keep the first token
    s = s.split()[0]
    if "://" in s:
        s = s.split("://", 1)[1]
    s = s.split("/", 1)[0].split(":", 1)[0].rstrip(".")
    while s.startswith("*."):
        s = s[2:]
    return s


def in_scope(host, target):
    return host == target or host.endswith("." + target)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, help="apex domain being enumerated (<apex>)")
    ap.add_argument("--outdir", default=".", help="directory holding phase outputs (default: .)")
    ap.add_argument("--inputs", nargs="*", help="explicit input files (default: the three phase files)")
    ap.add_argument("--output", help="output file (default: <outdir>/<apex>-all-subdomains.txt)")
    ap.add_argument("--json", action="store_true", help="print counts as JSON")
    args = ap.parse_args()

    target = args.target.strip().lower().rstrip(".")
    inputs = args.inputs or [os.path.join(args.outdir, target + suf) for suf in DEFAULT_SUFFIXES]
    output = args.output or os.path.join(args.outdir, target + "-all-subdomains.txt")

    merged = set()
    counts = {}
    missing = []
    for path in inputs:
        if not os.path.isfile(path):
            missing.append(path)
            continue
        found = set()
        for line in read_lines(path):
            host = normalise(line)
            if host and in_scope(host, target):
                found.add(host)
        counts[os.path.basename(path)] = len(found)
        merged |= found

    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    with open(output, "w", encoding="utf-8", newline="\n") as fh:
        for host in sorted(merged):
            fh.write(host + "\n")

    result = {"target": target, "output": output, "per_file": counts,
              "missing": missing, "total_unique": len(merged)}
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for name, n in counts.items():
            print(f"{name}: {n}")
        for path in missing:
            print(f"missing (skipped): {path}")
        print(f"total unique: {len(merged)} -> {output}")
    return 0 if merged else 1


if __name__ == "__main__":
    sys.exit(main())
