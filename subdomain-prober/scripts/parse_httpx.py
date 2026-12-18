#!/usr/bin/env python3
"""Split ProjectDiscovery httpx JSON-lines output into triage lists.

Usage:
    python scripts/parse_httpx.py <outdir>/<target>-live.json --target <target> [--outdir <outdir>] [--input-count N]

Writes (into --outdir, default: the directory of the JSON file):
    <target>-live.txt           every live URL, sorted and de-duplicated
    <target>-live-clean.txt     one URL per hostname (prefers https, then default port)
    <target>-200.txt            200 OK
    <target>-redirects.txt      301/302/303/307/308 (final code, or first hop when -follow-redirects was used)
    <target>-auth-required.txt  401/403
    <target>-interesting.txt    URLs worth manual review (keyword in title/URL, non-default port)
and prints a summary report. Python 3 standard library only; no network access.
"""
import argparse
import json
import os
import re
import sys
from urllib.parse import urlsplit

REDIRECT_CODES = {301, 302, 303, 307, 308}
AUTH_CODES = {401, 403}
DEFAULT_PORTS = {"80", "443"}
KEYWORDS = re.compile(
    r"admin|staging|stage|dev|debug|test|uat|internal|api|login|signin|sso|auth|dashboard|panel|console|jenkins|grafana|kibana",
    re.IGNORECASE,
)


def load(path):
    records = []
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                print(f"[warn] skipping malformed JSON on line {n}", file=sys.stderr)
                continue
            if rec.get("url") and not rec.get("failed"):
                records.append(rec)
    return records


def port_of(rec):
    port = str(rec.get("port") or "")
    if not port:
        parts = urlsplit(rec["url"])
        port = str(parts.port or (443 if parts.scheme == "https" else 80))
    return port


def is_redirect(rec):
    """True if the host answered with a 3xx. With -follow-redirects httpx reports the
    final status in status_code and the hop codes in chain_status_codes."""
    if rec.get("status_code") in REDIRECT_CODES:
        return True
    chain = rec.get("chain_status_codes") or []
    return bool(chain) and chain[0] in REDIRECT_CODES


def sub_tokens(url):
    """Hostname tokens left of the apex (last two labels), split on '.', '-' and digits."""
    labels = (urlsplit(url).hostname or "").lower().split(".")[:-2]
    return [t for label in labels for t in re.split(r"[-\d]+", label) if t]


def write_list(path, items):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(items) + ("\n" if items else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json_file", help="httpx -json output file")
    ap.add_argument("--target", required=True, help="target name used as the output file prefix")
    ap.add_argument("--outdir", help="output directory (default: directory of json_file)")
    ap.add_argument("--input-count", type=int, help="number of input subdomains, for the report")
    args = ap.parse_args()

    if not os.path.isfile(args.json_file):
        sys.exit(f"[error] not found: {args.json_file}")
    outdir = args.outdir or os.path.dirname(os.path.abspath(args.json_file))
    os.makedirs(outdir, exist_ok=True)

    data = load(args.json_file)
    urls = sorted({d["url"] for d in data})
    code200 = sorted({d["url"] for d in data if d.get("status_code") == 200})
    redirects = sorted({d["url"] for d in data if is_redirect(d)})
    auth = sorted({d["url"] for d in data if d.get("status_code") in AUTH_CODES})

    # One URL per hostname: prefer https, then a default port.
    best = {}
    for d in data:
        host = (urlsplit(d["url"]).hostname or "").lower()
        rank = (urlsplit(d["url"]).scheme != "https", port_of(d) not in DEFAULT_PORTS, d["url"])
        if host and (host not in best or rank < best[host][0]):
            best[host] = (rank, d["url"])
    clean = sorted(v[1] for v in best.values())

    interesting = []
    for d in sorted(data, key=lambda r: r["url"]):
        reasons = []
        title = d.get("title") or ""
        if KEYWORDS.search(title) or any(KEYWORDS.fullmatch(tok) for tok in sub_tokens(d["url"])):
            reasons.append("keyword")
        if port_of(d) not in DEFAULT_PORTS:
            reasons.append(f"port {port_of(d)}")
        if reasons:
            interesting.append(f"{d['url']} - {d.get('status_code')} - {title} [{', '.join(reasons)}]")

    t = args.target
    files = {
        f"{t}-live.txt": urls,
        f"{t}-live-clean.txt": clean,
        f"{t}-200.txt": code200,
        f"{t}-redirects.txt": redirects,
        f"{t}-auth-required.txt": auth,
        f"{t}-interesting.txt": interesting,
    }
    for name, items in files.items():
        write_list(os.path.join(outdir, name), items)

    other = len(set(urls) - set(code200) - set(redirects) - set(auth))
    print("=== Probing Complete ===")
    print(f"Target: {t}")
    if args.input_count is not None:
        print(f"Input subdomains: {args.input_count}")
    print(f"Live webservers: {len(urls)} (unique hosts: {len(clean)})")
    print()
    print("Breakdown:")
    print(f"  200 OK: {len(code200)}")
    print(f"  Redirects: {len(redirects)}")
    print(f"  Auth Required: {len(auth)}")
    print(f"  Other: {other}")
    print(f"  Flagged for review: {len(interesting)}")
    print()
    print("Output files:")
    print(f"  {os.path.join(outdir, t + '-live.json')}")
    for name in files:
        print(f"  {os.path.join(outdir, name)}")


if __name__ == "__main__":
    main()
