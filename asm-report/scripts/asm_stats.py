#!/usr/bin/env python3
"""asm_stats.py - offline: read httpx output and print the numbers the ASM report must
quote, with httpx rows deduplicated to one record per hostname. Makes no network
requests. Python 3 stdlib only; any OS.

httpx probes several schemes/ports per host, so rows != hosts. This script collapses
rows by hostname (preferring https, then a 2xx, then the lowest status code) and
reports both counts so the stat band, the asset table and the methodology note agree.

Usage (from the skill folder):
    python3 scripts/asm_stats.py --httpx <dir>/httpx.jsonl [--subs <dir>/subs.txt]
                                 [--apex <apex> --apex <apex2>] [--json out.json]
    python3 scripts/asm_stats.py --httpx a/httpx.jsonl b/httpx.jsonl --subs a/subs.txt b/subs.txt
    python3 scripts/asm_stats.py --httpx recon/<project>/subs/*/*-live.json \
        --subs recon/<project>/subs/*/*-all-subdomains.txt \
        --apex-file recon/<project>/apex/apexes-all-owned.txt --json recon/<project>/asm/asm-stats.json
    python3 scripts/asm_stats.py --live-tsv <dir>/live.txt     # fallback: url<TAB>status<TAB>webserver<TAB>title

--apex-file reads one apex per line (BOM-tolerant); combined with any --apex values.
Wildcards in file arguments are expanded by the script too (for Windows shells).
"""
import argparse
import collections
import glob
import ipaddress
import json
import os
import sys
import urllib.parse


def host_of(rec):
    for key in ("url", "input"):
        v = rec.get(key)
        if v:
            if "://" not in v:
                v = "http://" + v
            h = urllib.parse.urlsplit(v).hostname
            if h:
                return h.lower().rstrip(".")
    return None


def is_ip(v):
    try:
        ipaddress.ip_address(str(v))
        return True
    except ValueError:
        return False


def ips_of(rec):
    ips = list(rec.get("a") or []) + list(rec.get("aaaa") or [])
    if rec.get("host_ip"):
        ips.append(rec["host_ip"])
    h = rec.get("host")  # older httpx versions put the resolved IP in "host"
    if h and is_ip(h):
        ips.append(h)
    return [str(ip) for ip in ips if is_ip(ip)]


def rank(rec):
    url = rec.get("url", "")
    try:
        sc = int(rec.get("status_code") or 999)
    except (TypeError, ValueError):
        sc = 999
    return (0 if url.startswith("https://") else 1, 0 if 200 <= sc < 300 else 1, sc)


def load_jsonl(path):
    rows, bad = [], 0
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            try:
                rows.append(json.loads(ln))
            except ValueError:
                bad += 1
    if bad:
        print(f"[!] skipped {bad} unparseable line(s) in {path}", file=sys.stderr)
    return rows


def load_tsv(path):
    rows = []
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        for ln in fh:
            parts = ln.rstrip("\n").split("\t")
            if not parts or not parts[0].strip():
                continue
            rec = {"url": parts[0].strip()}
            if len(parts) > 1 and parts[1].strip().isdigit():
                rec["status_code"] = int(parts[1])
            if len(parts) > 2:
                rec["webserver"] = parts[2].strip()
            if len(parts) > 3:
                rec["title"] = parts[3].strip()
            rows.append(rec)
    return rows


def main():
    ap = argparse.ArgumentParser(description="Offline ASM report stats from httpx output")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--httpx", nargs="+", help="httpx JSON lines file(s); several = multi-apex run")
    src.add_argument("--live-tsv", nargs="+", help="TSV fallback file(s): url, status, webserver, title")
    ap.add_argument("--subs", nargs="+", help="all enumerated names, one per line (file(s))")
    ap.add_argument("--apex", action="append", default=[], help="in-scope apex (repeatable)")
    ap.add_argument("--apex-file", nargs="+", default=[],
                    help="file(s) with one in-scope apex per line, e.g. apex/apexes-all-owned.txt")
    ap.add_argument("--json", help="also write the summary (incl. deduped hosts) to this file")
    a = ap.parse_args()
    # Expand wildcards ourselves: Windows PowerShell/cmd pass "subs/*/*-live.json" literally.
    for key in ("httpx", "live_tsv", "subs", "apex_file"):
        vals = getattr(a, key)
        if vals:
            out = []
            for v in vals:
                hits = sorted(glob.glob(v)) if any(c in v for c in "*?[") else []
                out += hits or [v]
            kept = [v for v in out if os.path.isfile(v)]
            for v in out:
                if v not in kept:
                    print(f"[!] no such file, ignored: {v}", file=sys.stderr)
            setattr(a, key, kept)
    for path in a.apex_file:
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            a.apex += [ln.strip().lower().rstrip(".") for ln in fh
                       if ln.strip() and not ln.lstrip().startswith("#")]
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # non-ASCII tech names on legacy consoles

    rows = []
    for path in (a.httpx or []):
        rows += load_jsonl(path)
    for path in (a.live_tsv or []):
        rows += load_tsv(path)
    by_host = collections.defaultdict(list)
    for r in rows:
        h = host_of(r)
        if h:
            by_host[h].append(r)

    hosts = {}
    for h, recs in by_host.items():
        recs.sort(key=rank)
        best = dict(recs[0])
        best["_all_urls"] = sorted({r.get("url", "") for r in recs if r.get("url")})
        best["_ips"] = sorted({ip for r in recs for ip in ips_of(r)})
        best["_tech"] = sorted({t for r in recs for t in (r.get("tech") or [])})
        best["_cname"] = sorted({c for r in recs for c in (r.get("cname") or [])})
        hosts[h] = best

    status = collections.Counter(str(v.get("status_code", "n/a")) for v in hosts.values())
    subs = None
    if a.subs:
        names = set()
        for path in a.subs:
            with open(path, encoding="utf-8-sig", errors="replace") as fh:
                names |= {ln.strip().lower() for ln in fh if ln.strip()}
        subs = len(names)
    tech_counts = collections.Counter(t for v in hosts.values() for t in v["_tech"])
    server_counts = collections.Counter((v.get("webserver") or "n/a") for v in hosts.values())
    tls_flags = sorted(h for h, v in hosts.items()
                       if isinstance(v.get("tls"), dict)
                       and any(v["tls"].get(k) for k in ("expired", "self_signed", "mismatched", "revoked", "untrusted")))

    summary = {
        "apex_domains": len(set(a.apex)) if a.apex else None,
        "subdomains_enumerated": subs,
        "httpx_rows": len(rows),
        "live_hosts_unique": len(hosts),
        "unique_ips": len({ip for v in hosts.values() for ip in v["_ips"]}),
        "technologies": len({t for v in hosts.values() for t in v["_tech"]}),
        "status_distribution_by_host": dict(sorted(status.items())),
        "hosts_with_cname": sum(1 for v in hosts.values() if v["_cname"]),
        "hosts_with_tls_issue_flags": tls_flags,
        "top_technologies": dict(tech_counts.most_common(15)),
        "webserver_distribution": dict(server_counts.most_common(15)),
    }
    for k, v in summary.items():
        print(f"{k:28} {v}")
    print("\nBasis: one asset-table row per unique hostname; 'httpx_rows' counts raw scheme/port probes.")

    if a.json:
        out = dict(summary)
        out["hosts"] = {h: {"url": v.get("url"), "all_urls": v["_all_urls"],
                            "status_code": v.get("status_code"), "title": v.get("title"),
                            "webserver": v.get("webserver"), "ips": v["_ips"],
                            "tech": v["_tech"], "cname": v["_cname"], "tls": v.get("tls")}
                        for h, v in sorted(hosts.items())}
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=2)
        print(f"wrote {a.json}")


if __name__ == "__main__":
    main()
