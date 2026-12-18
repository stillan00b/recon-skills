#!/usr/bin/env python3
"""Pull subdomains of a domain from crt.sh certificate-transparency logs.

Usage: python scripts/crtsh.py <target> [-o <outfile>] [--retries N] [--timeout S]

Writes one lowercase hostname per line (wildcard "*." prefixes stripped, only
names ending in the target kept). Stdlib only; works on Linux, macOS, Windows.
crt.sh is slow and often returns 502/504 - the script retries with backoff.
"""
import argparse
import json
import sys
import time
import urllib.parse
import urllib.request


def fetch(target: str, retries: int, timeout: int):
    url = "https://crt.sh/?q=" + urllib.parse.quote(f"%.{target}") + "&output=json"
    req = urllib.request.Request(url, headers={"User-Agent": "subdomain-passive/1.0"})
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace") or "[]")
        except Exception as exc:  # network errors, HTTP 5xx, bad JSON
            last_err = exc
            print(f"crt.sh attempt {attempt}/{retries} failed: {exc}", file=sys.stderr)
            if attempt < retries:
                time.sleep(5 * attempt)
    raise SystemExit(f"crt.sh unavailable after {retries} attempts: {last_err}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("target", help="apex domain, e.g. example.com")
    ap.add_argument("-o", "--output", help="output file (default: stdout)")
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=60)
    args = ap.parse_args()

    target = args.target.strip().lower().rstrip(".")
    names = set()
    for entry in fetch(target, args.retries, args.timeout):
        for raw in str(entry.get("name_value", "")).splitlines():
            host = raw.strip().lower().rstrip(".")
            if host.startswith("*."):
                host = host[2:]
            if host == target or host.endswith("." + target):
                names.add(host)

    out = "\n".join(sorted(names)) + ("\n" if names else "")
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(out)
        print(f"crt.sh: {len(names)} names -> {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
