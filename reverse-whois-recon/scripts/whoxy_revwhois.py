#!/usr/bin/env python3
"""Whoxy reverse-WHOIS helper (Python 3 stdlib only, cross-platform).

Subcommands
  history  <apex> [<apex> ...]   save Whoxy historical WHOIS JSON (--live: also current WHOIS)
  live     <apex> [<apex> ...]   save Whoxy current WHOIS JSON only (fallback for a failed local whois)
  pivots   [--extra <file>]       extract registrant org / email / name pivots from saved data
  reverse                         reverse-WHOIS the pivots and write deduped candidate apexes;
                                  spends at most WHOXY_MAX_QUERIES queries (default 50) and writes
                                  what was left out to pivots-not-queried.txt
  owned                           write apexes-owned.txt (OWNED only) from <outdir>/attribution.tsv

All files are read from / written to --outdir. If --outdir is omitted, --project <project>
gives the package default recon/<project>/revwhois (relative to the current directory).
The API key is read from the WHOXY_API_KEY environment variable and is never printed.

Exit codes: 0 ok; 1 error (Whoxy status_reason is printed; partial results are kept);
2 WHOXY_API_KEY not set (pivots, reverse --dry-run and owned need no key).

Examples (run from your working directory, not the skill folder)
  python <skill-dir>/scripts/whoxy_revwhois.py history <apex> [<apex> ...] --project <project>
  python <skill-dir>/scripts/whoxy_revwhois.py live <apex> --project <project>
  python <skill-dir>/scripts/whoxy_revwhois.py pivots --project <project> --extra recon/<project>/acq/pivots-registrant.txt
  python <skill-dir>/scripts/whoxy_revwhois.py reverse --project <project> --dry-run
  python <skill-dir>/scripts/whoxy_revwhois.py reverse --outdir <outdir>
  python <skill-dir>/scripts/whoxy_revwhois.py owned --project <project>
"""
import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = "https://api.whoxy.com/"
PRIVACY_RE = re.compile(
    r"privacy|protect|proxy|redacted|private|withheld|whoisguard|not disclosed|"
    r"data protected|gdpr|contact privacy|domains by proxy|perfect privacy|masking",
    re.I,
)
DOMAIN_RE = re.compile(
    r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$"
)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z0-9-]{2,63}$", re.I)
CONTACTS = ("registrant_contact", "administrative_contact", "technical_contact", "billing_contact")
# Lines in plain-text `whois` output: "Registrant Organization: X", "Admin Email: Y", ...
TEXT_RE = re.compile(
    r"^\s*(registrant|admin|administrative|tech|technical|billing)\s*"
    r"(organization|organisation|org|name|e-?mail)\s*:\s*(.+?)\s*$",
    re.I | re.M,
)


class WhoxyError(Exception):
    pass


def die(msg, code=1):
    print(f"[!] {msg}", file=sys.stderr)
    sys.exit(code)


def read_text(p):
    """Read a text file written by any shell (UTF-8 with/without BOM, or the UTF-16
    that Windows PowerShell 5.1 `>` produces)."""
    with open(p, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace")
    return raw.decode("utf-8-sig", "replace")


def api_key():
    key = os.environ.get("WHOXY_API_KEY", "").strip()
    if not key:
        die("WHOXY_API_KEY not set. Get a key at https://www.whoxy.com/ (account -> API key), then "
            "bash: export WHOXY_API_KEY=...; PowerShell: $env:WHOXY_API_KEY='...'", 2)
    return key


def call(params, timeout=60):
    params = dict(params, key=api_key())
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "reverse-whois-recon/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:  # network / JSON error; do not echo the URL (contains key)
        raise WhoxyError(f"Whoxy request failed: {type(e).__name__}: {str(e).replace(params['key'], '***')}")
    if str(data.get("status")) != "1":
        raise WhoxyError(f"Whoxy returned status={data.get('status')}: {data.get('status_reason', 'unknown reason')}")
    return data


def clean(v):
    v = (v or "").strip().strip('"')
    if not v or PRIVACY_RE.search(v):
        return ""
    return v


def save_json(a, apex, suffix, data):
    p = os.path.join(a.outdir, f"{apex}-{suffix}.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return p


def fetch_apexes(a, want_history, want_live):
    """One apex failing does not stop the others; exit 1 at the end if any call failed."""
    os.makedirs(a.outdir, exist_ok=True)
    api_key()  # exit 2 before any work if the key is not set
    failed = []
    for apex in a.apexes:
        apex = apex.strip().lower().rstrip(".")
        if want_history:
            try:
                data = call({"history": apex})
                p = save_json(a, apex, "history", data)
                n = data.get("total_records_found", len(data.get("whois_records", []) or []))
                print(f"[+] {apex}: {n} historical records -> {p}")
            except WhoxyError as e:
                failed.append(f"{apex} history: {e}")
                print(f"[!] {apex}: history failed: {e}", file=sys.stderr)
        if want_live:
            try:
                p = save_json(a, apex, "whois", call({"whois": apex}))
                print(f"[+] {apex}: live WHOIS -> {p}")
            except WhoxyError as e:
                failed.append(f"{apex} live: {e}")
                print(f"[!] {apex}: live WHOIS failed: {e}", file=sys.stderr)
        time.sleep(a.delay)
    if failed:
        die(f"{len(failed)} Whoxy call(s) failed: " + " | ".join(failed))


def cmd_history(a):
    fetch_apexes(a, True, a.live)


def cmd_live(a):
    fetch_apexes(a, False, True)


def add(bucket, kind, value, source):
    value = clean(value)
    if not value:
        return
    if kind == "emails":
        value = value.lower()
        if not EMAIL_RE.match(value):
            return
    bucket[kind].setdefault(value, set()).add(source)


def from_record(rec, bucket, source):
    for c in CONTACTS:
        ct = rec.get(c) or {}
        add(bucket, "companies", ct.get("company_name"), source)
        add(bucket, "emails", ct.get("email_address"), source)
        add(bucket, "names", ct.get("full_name"), source)


def cmd_pivots(a):
    os.makedirs(a.outdir, exist_ok=True)
    bucket = {"companies": {}, "emails": {}, "names": {}}
    for p in glob.glob(os.path.join(a.outdir, "*-history.json")) + glob.glob(os.path.join(a.outdir, "*-whois.json")):
        src = os.path.basename(p)
        data = json.loads(read_text(p))
        for rec in data.get("whois_records", []) or []:
            from_record(rec, bucket, src)
        if "registrant_contact" in data:  # live whois JSON
            from_record(data, bucket, src)
    for p in glob.glob(os.path.join(a.outdir, "*-whois.txt")):
        src = os.path.basename(p)
        text = read_text(p)
        for _role, field, val in TEXT_RE.findall(text):
            field = field.lower()
            kind = "emails" if "mail" in field else ("names" if field == "name" else "companies")
            add(bucket, kind, val, src)
    for p in a.extra or []:
        if not os.path.exists(p):
            print(f"[i] extra pivot file not found, nothing added: {p}")
            continue
        src = os.path.basename(p)
        for v in read_lines(p):
            add(bucket, "emails" if EMAIL_RE.match(v) else "companies", v, src)
    for kind, vals in bucket.items():
        p = os.path.join(a.outdir, f"pivots-{kind}.txt")
        with open(p, "w", encoding="utf-8") as f:
            for v in sorted(vals, key=str.lower):
                f.write(v + "\n")
        print(f"[+] {kind}: {len(vals)} -> {p}")
        for v in sorted(vals, key=str.lower):
            print(f"    {v}  (from {', '.join(sorted(vals[v]))})")


def read_lines(p):
    if not os.path.exists(p):
        return []
    lines = (l.strip() for l in read_text(p).splitlines())
    return [l for l in lines if l and not l.startswith("#")]


def query_cap(a):
    """Max credit-spending reverse queries: --max-queries, else WHOXY_MAX_QUERIES, else 50."""
    if a.max_queries is not None:
        return max(0, a.max_queries)
    raw = os.environ.get("WHOXY_MAX_QUERIES", "").strip()
    if not raw:
        return 50
    try:
        return max(0, int(raw))
    except ValueError:
        print(f"[!] WHOXY_MAX_QUERIES={raw!r} is not a number; using 50", file=sys.stderr)
        return 50


def write_not_queried(a, rows):
    p = os.path.join(a.outdir, "pivots-not-queried.txt")
    os.makedirs(a.outdir, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("# pivots left out of (or only partly covered by) the last reverse run\n")
        f.write("# type<TAB>pivot<TAB>reason\n")
        for k, v, why in rows:
            f.write(f"{k}\t{v}\t{why}\n")
    print(f"[+] {len(rows)} pivot(s) not or only partly queried -> {p}")
    for k, v, why in rows:
        print(f"    {k}: {v}  ({why})")


def cmd_reverse(a):
    types = [t.strip() for t in a.types.split(",") if t.strip()]
    param = {"companies": "company", "company": "company", "emails": "email", "email": "email",
             "names": "name", "name": "name"}
    jobs = []
    for t in types:
        if t not in param:
            die(f"unknown pivot type '{t}' (use company,email,name)")
        kind = {"company": "companies", "email": "emails", "name": "names"}[param[t]]
        for v in read_lines(os.path.join(a.outdir, f"pivots-{kind}.txt")):
            if (param[t], v) not in jobs:
                jobs.append((param[t], v))
    cap = query_cap(a)
    over = f"over WHOXY_MAX_QUERIES (cap {cap})"
    print(f"[i] {len(jobs)} pivot(s) queued, up to {a.max_pages} page(s) each; "
          f"each page is one credit-spending query; cap WHOXY_MAX_QUERIES={cap}")
    print(f"[i] credit-spending queries: at least {min(len(jobs), cap)}, at most {min(len(jobs) * a.max_pages, cap)}; "
          f"pivots within cap: {min(len(jobs), cap)}; pivots over cap: {max(0, len(jobs) - cap)}")
    if a.dry_run:
        for n, (k, v) in enumerate(jobs, 1):
            print(f"    {k}: {v}" + ("" if n <= cap else f"  [{over}: will not be queried]"))
        return
    if jobs and not os.environ.get("WHOXY_API_KEY", "").strip():
        write_not_queried(a, [(k, v, "WHOXY_API_KEY not set") for k, v in jobs])
        api_key()  # exits 2 with the where-to-get-a-key message; earlier candidates are left untouched
    found = {}
    queries = 0
    error = None
    fetched = [0] * len(jobs)   # pages fetched per pivot
    totals = [None] * len(jobs)  # total pages Whoxy reports per pivot

    def fetch(i, page):
        nonlocal queries
        k, v = jobs[i]
        data = call({"reverse": "whois", k: v, "mode": "micro", "page": page})
        queries += 1
        fetched[i] = page
        totals[i] = int(data.get("total_pages") or 1)
        p = os.path.join(a.outdir, f"rev-{k}-{i + 1}-p{page}.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        for r in data.get("search_result", []) or []:
            d = (r.get("domain_name") or "").strip().lower().rstrip(".")
            if DOMAIN_RE.match(d):
                found.setdefault(d, set()).add(f"{k}={v}")
        print(f"[+] {k}={v!r} page {page}/{totals[i]}: {data.get('total_results', '?')} total results")
        time.sleep(a.delay)

    try:
        # pass 1: page 1 of every pivot (so the cap cuts extra pages before it cuts pivots)
        for i in range(len(jobs)):
            if queries >= cap:
                break
            fetch(i, 1)
        # pass 2: remaining pages, pivot by pivot, while the cap allows
        for i in range(len(jobs)):
            while fetched[i] and fetched[i] < min(totals[i], a.max_pages) and queries < cap:
                fetch(i, fetched[i] + 1)
    except WhoxyError as e:  # keep what was already paid for, then report the error
        error = str(e)
    why_stop = f"Whoxy error: {error}" if error else over
    left = []
    for i, (k, v) in enumerate(jobs):
        if not fetched[i]:
            left.append((k, v, f"{why_stop}: not queried"))
            continue
        why = []
        want = min(totals[i], a.max_pages)
        if fetched[i] < want:
            why.append(f"{why_stop}: pages {fetched[i] + 1}..{want} of {totals[i]} not fetched")
        if totals[i] > a.max_pages:
            why.append(f"pages {a.max_pages + 1}..{totals[i]} not fetched (--max-pages {a.max_pages})")
        if why:
            left.append((k, v, "; ".join(why)))
    os.makedirs(a.outdir, exist_ok=True)
    cand = os.path.join(a.outdir, "revwhois-candidates.txt")
    with open(cand, "w", encoding="ascii", newline="\n") as f:  # httpx input: ASCII, no BOM
        for d in sorted(found):
            f.write(d + "\n")
    with open(os.path.join(a.outdir, "revwhois-candidates-pivots.tsv"), "w", encoding="utf-8", newline="\n") as f:
        for d in sorted(found):
            f.write(d + "\t" + "; ".join(sorted(found[d])) + "\n")
    print(f"[+] {queries} reverse queries run (cap {cap}); {sum(1 for n in fetched if n)}/{len(jobs)} pivots queried; "
          f"{len(found)} unique candidate domains -> {cand}")
    write_not_queried(a, left)
    if error:
        die(f"{error} (stopped early; partial candidates above were saved)")


VERDICTS = ("OWNED", "LIKELY", "PARKED", "UNRELATED")


def cmd_owned(a):
    """Read <outdir>/attribution.tsv (apex<TAB>verdict[<TAB>pivot<TAB>evidence], '#' = comment)
    and write apexes-owned.txt: OWNED only, sorted unique, ASCII, LF, no BOM."""
    src = os.path.join(a.outdir, "attribution.tsv")
    if not os.path.exists(src):
        die(f"{src} not found; write the attribution table first (see SKILL.md step 7)")
    owned, counts = set(), {v: 0 for v in VERDICTS}
    for n, line in enumerate(read_lines(src), 1):
        cols = [c.strip() for c in line.split("\t")]
        if len(cols) < 2 or cols[0].lower() == "apex":  # header / malformed
            continue
        apex, verdict = cols[0].lower().rstrip("."), cols[1].upper()
        if verdict not in VERDICTS:
            print(f"[!] line {n}: unknown verdict '{cols[1]}' for {apex} (use {'/'.join(VERDICTS)})", file=sys.stderr)
            continue
        try:
            apex = apex.encode("idna").decode("ascii")
        except UnicodeError:
            print(f"[!] line {n}: cannot convert '{apex}' to ASCII; skipped", file=sys.stderr)
            continue
        if not DOMAIN_RE.match(apex):
            print(f"[!] line {n}: '{apex}' is not a valid domain; skipped", file=sys.stderr)
            continue
        counts[verdict] += 1
        if verdict == "OWNED":
            owned.add(apex)
    p = os.path.join(a.outdir, "apexes-owned.txt")
    with open(p, "w", encoding="ascii", newline="\n") as f:
        for d in sorted(owned):
            f.write(d + "\n")
    print("[+] " + " | ".join(f"{v} {counts[v]}" for v in VERDICTS))
    print(f"[+] {len(owned)} OWNED apex(es) -> {p}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", default=None,
                    help="working/output directory (default: recon/<project>/revwhois, needs --project)")
    ap.add_argument("--project", default=None, help="project slug; sets the default outdir recon/<project>/revwhois")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between API calls (default 1)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("history", help="fetch historical WHOIS for seed apexes (--live: also current WHOIS)")
    h.add_argument("apexes", nargs="+")
    h.add_argument("--live", action="store_true", help="also fetch current WHOIS via Whoxy for the same apexes")
    lv = sub.add_parser("live", help="fetch current WHOIS via Whoxy only (fallback when local whois failed)")
    lv.add_argument("apexes", nargs="+")
    pv = sub.add_parser("pivots", help="extract pivots from <outdir>/*-history.json, *-whois.json, *-whois.txt")
    pv.add_argument("--extra", action="append", default=[], metavar="FILE",
                    help="also add pivots from this file (one org or email per line, '#' = comment); repeatable")
    r = sub.add_parser("reverse", help="reverse-WHOIS pivots from <outdir>/pivots-*.txt")
    r.add_argument("--types", default="company,email,name",
                   help="pivot types to query: company,email,name (default: all three)")
    r.add_argument("--max-pages", type=int, default=5, help="max result pages per pivot (default 5)")
    r.add_argument("--max-queries", type=int, default=None,
                   help="max credit-spending queries this run (default: env WHOXY_MAX_QUERIES, else 50)")
    r.add_argument("--dry-run", action="store_true",
                   help="print the query count against the cap and exit; no credits spent, no files written")
    sub.add_parser("owned", help="write apexes-owned.txt (OWNED only) from <outdir>/attribution.tsv")
    for p in (h, lv, r):
        p.add_argument("--delay", type=float, default=argparse.SUPPRESS)
    for name in ("history", "live", "pivots", "reverse", "owned"):
        sub.choices[name].add_argument("--outdir", default=argparse.SUPPRESS)
        sub.choices[name].add_argument("--project", default=argparse.SUPPRESS)
    a = ap.parse_args()
    if not a.outdir:
        if not a.project:
            die("give --outdir <outdir> or --project <project> (default outdir recon/<project>/revwhois)")
        a.outdir = os.path.join("recon", a.project, "revwhois")
    try:
        {"history": cmd_history, "live": cmd_live, "pivots": cmd_pivots, "reverse": cmd_reverse, "owned": cmd_owned}[a.cmd](a)
    except WhoxyError as e:
        die(str(e))


if __name__ == "__main__":
    main()
