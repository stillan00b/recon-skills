#!/usr/bin/env python3
"""Filter wildcard-DNS noise out of a dnsx brute-force result (Python 3 stdlib only, any OS).

Inputs:
  --raw             dnsx output written with `-a -resp -nc` (lines like `host [A] [1.2.3.4]`)
  --wildcard-check  dnsx `-a -resp -nc` output for random non-existent labels (may be missing or
                    empty: then no wildcard IPs are known and nothing is removed)
  --out             hostnames kept, one per line, sorted, UTF-8 without BOM, LF line endings

A host is removed when every A record it returned is one of the wildcard IPs.
Always writes --out (possibly empty) and prints a one-line JSON summary.
"""
import argparse
import json
import os
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
IP = re.compile(r"\[(\d{1,3}(?:\.\d{1,3}){3})\]")


def read_lines(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", errors="ignore") as fh:
        return [ANSI.sub("", line).strip() for line in fh if line.strip()]


def parse(path):
    """Return {host: set(ips)} from dnsx -resp output."""
    hosts = {}
    for line in read_lines(path):
        host = line.split()[0].rstrip(".").lower()
        if not host:
            continue
        hosts.setdefault(host, set()).update(IP.findall(line))
    return hosts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--wildcard-check", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    wildcard_ips = set()
    for ips in parse(args.wildcard_check).values():
        wildcard_ips |= ips

    raw = parse(args.raw)
    kept = sorted(h for h, ips in raw.items() if not (wildcard_ips and ips and ips <= wildcard_ips))

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join(h + "\n" for h in kept))

    print(json.dumps({
        "raw_found": os.path.exists(args.raw),
        "wildcard": bool(wildcard_ips),
        "wildcard_ips": sorted(wildcard_ips),
        "raw_hosts": len(raw),
        "kept": len(kept),
        "removed": len(raw) - len(kept),
        "out": args.out,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
