#!/usr/bin/env python3
"""Enumerate the apex domains in the Microsoft 365 / Entra ID tenant behind a domain.

Data source: the keyless JSON API at https://tenant.fyi (snapshot database of
tenant -> domain mappings). Standard library only.

    python tenant_domains.py <target>
    python tenant_domains.py <target> --project <project>
    python tenant_domains.py <target> --project <project> --include-inactive
    python tenant_domains.py <target> --project <project> --include-inactive --shared-tenant
    python tenant_domains.py --tenant-id <tenant-uuid> --project <project> --include-inactive
    python tenant_domains.py --search-tenants "<org name>" --project <project>

Files go to recon/<project>/tenant (relative to the current directory) by
default; <project> = --project, else the target's registrable apex. An explicit
--out always wins. Written there: <slug>-tenant-domains.json, <slug>-apex.txt
and apexes-owned.txt (active tenant apexes, merged with any earlier run in the
same folder, sorted unique, ASCII, LF, no BOM). --shared-tenant (MSP / reseller /
mixed tenant) labels every apex LIKELY and takes this tenant's apexes out of
apexes-owned.txt. --search-tenants with --project or --out also saves the raw
search JSON as tenant-search-<name>.json in the same folder.

The Public Suffix List is cached next to this script in .cache/ (override the
file location with the RECON_PSL_CACHE environment variable).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://tenant.fyi/api"
UA = "recon-tenant-domains/1.0 (python-urllib)"
PSL_URL = "https://publicsuffix.org/list/public_suffix_list.dat"
PSL_CACHE = os.environ.get("RECON_PSL_CACHE") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".cache", "public_suffix_list.dat")
PSL_MAX_AGE = 30 * 86400
MS_SUFFIXES = (".onmicrosoft.com", ".onmicrosoft.us", ".onmicrosoft.de", ".partner.onmschina.cn")
# Used only if the Public Suffix List cannot be downloaded and no cache exists.
FALLBACK_2LD = {"co", "com", "net", "org", "gov", "edu", "ac", "or", "ne", "go", "mil", "nom", "ltd", "plc"}


def warn(msg: str) -> None:
    print(f"[!] {msg}", file=sys.stderr)


# ---------------------------------------------------------------- HTTP

def get_json(path: str, params: dict | None = None, retries: int = 4):
    """GET an API path. Returns (status, parsed_json_or_None)."""
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:  # 50 req / 10 s per IP; a 429 lasts 10 s
                time.sleep(11)
                continue
            if e.code in (502, 503, 504) and attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
                continue
            try:
                body = json.loads(e.read().decode("utf-8"))
            except Exception:
                body = None
            return e.code, body
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == retries - 1:
                raise SystemExit(f"[x] network error talking to tenant.fyi: {e}")
            time.sleep(2 * (attempt + 1))
    raise SystemExit("[x] tenant.fyi kept rate-limiting (429); try again in a minute")


# ---------------------------------------------------------------- Public Suffix List

class PSL:
    """Minimal Public Suffix List matcher (ICANN section only, so that private
    suffixes like onmicrosoft.com or azurewebsites.net do not mint fake apexes)."""

    def __init__(self) -> None:
        self.rules: set[str] = set()
        self.wild: set[str] = set()
        self.exc: set[str] = set()
        self.loaded = self._load()

    def _text(self) -> str | None:
        fresh = os.path.exists(PSL_CACHE) and time.time() - os.path.getmtime(PSL_CACHE) < PSL_MAX_AGE
        if not fresh:
            try:
                req = urllib.request.Request(PSL_URL, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = r.read()
                try:
                    os.makedirs(os.path.dirname(os.path.abspath(PSL_CACHE)), exist_ok=True)
                    with open(PSL_CACHE, "wb") as f:
                        f.write(data)
                except OSError as e:
                    warn(f"could not write the PSL cache ({e}); using the downloaded copy without caching")
                    return data.decode("utf-8")
            except Exception as e:
                if not os.path.exists(PSL_CACHE):
                    warn(f"could not download the Public Suffix List ({e}); using a rough heuristic for apex detection")
                    return None
                warn("could not refresh the Public Suffix List; using the cached copy")
        with open(PSL_CACHE, "r", encoding="utf-8") as f:
            return f.read()

    def _load(self) -> bool:
        text = self._text()
        if text is None:
            return False
        icann = text.split("// ===END ICANN DOMAINS===")[0]
        for line in icann.splitlines():
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            rule = line.split()[0].lower()
            target = self.rules
            if rule.startswith("!"):
                rule, target = rule[1:], self.exc
            elif rule.startswith("*."):
                rule, target = rule[2:], self.wild
            try:
                rule = rule.encode("idna").decode("ascii")
            except Exception:
                pass
            target.add(rule)
        return True

    def apex(self, domain: str) -> str | None:
        """Registrable domain (eTLD+1) of `domain`, or None if it is itself a public suffix."""
        labels = domain.lower().strip(".").split(".")
        if len(labels) < 2:
            return None
        if not self.loaded:
            n = 3 if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in FALLBACK_2LD else 2
            return ".".join(labels[-n:])
        suffix_len = 1  # default rule "*"
        for i in range(len(labels)):
            cand = ".".join(labels[i:])
            n = len(labels) - i
            if cand in self.exc:
                suffix_len = n - 1
                break
            if cand in self.rules:
                suffix_len = max(suffix_len, n)
            if i + 1 < len(labels) and ".".join(labels[i + 1:]) in self.wild:
                suffix_len = max(suffix_len, n)
        if len(labels) <= suffix_len:
            return None
        return ".".join(labels[-(suffix_len + 1):])


# ---------------------------------------------------------------- core

def normalize(raw: str) -> str:
    s = raw.strip().lower()
    if "://" in s:
        s = urllib.parse.urlsplit(s).hostname or ""
    s = s.split("/")[0].split("@")[-1].split(":")[0].strip(".")
    if s.startswith("*."):
        s = s[2:]
    try:
        s = s.encode("idna").decode("ascii")
    except Exception:
        pass
    if not re.fullmatch(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+", s):
        raise SystemExit(f"[x] '{raw}' does not look like a domain")
    return s


def find_tenant(domain: str, psl: PSL):
    """Returns (looked_up_domain, lookup_json) for the first candidate that is in a tenant."""
    candidates = [domain]
    ap = psl.apex(domain)
    if ap and ap != domain:
        candidates.append(ap)
    last = None
    for cand in candidates:
        status, data = get_json(f"/domains/{urllib.parse.quote(cand)}")
        if status == 200 and data and data.get("tenant"):
            return cand, data
        last = (cand, data if status == 200 else {"status": f"http {status}", "detail": (data or {}).get("detail")})
    return last


def tenant_domains(tenant_id: str):
    domains, names, page = [], [], 1
    while True:
        status, data = get_json(f"/tenants/{tenant_id}", {"size": 500, "page": page})
        if status != 200 or not data:
            raise SystemExit(f"[x] tenant lookup failed (http {status}): {data}")
        names = data.get("tenant_names") or names
        batch = data.get("domains") or []
        domains.extend(batch)
        if not batch or len(domains) >= int(data.get("total") or 0):
            return data, names, domains
        page += 1


def sign_in_info(domains: list[str], failed: list[str] | None = None) -> dict[str, dict]:
    """Sign-in type per domain. Domains of a failed request are appended to `failed`."""
    out: dict[str, dict] = {}
    for i in range(0, len(domains), 50):
        chunk = domains[i:i + 50]
        status, data = get_json("/domains", {"d": ",".join(chunk)})
        if status != 200 or not data:
            warn(f"sign-in lookup failed for {len(chunk)} domains (http {status}); sign_in left null")
            if failed is not None:
                failed.extend(chunk)
            continue
        for r in data.get("results") or []:
            out[r.get("domain", "").lower()] = r
        if i + 50 < len(domains):
            time.sleep(0.25)
    return out


def build(raw: str, managed_only: bool, include_inactive: bool, psl: PSL | None = None,
          tenant_id: str | None = None, shared_tenant: bool = False) -> dict:
    psl = psl or PSL()
    if tenant_id:  # direct tenant run (a tenant found with --search-tenants)
        query = tenant_id.strip().lower()
        if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", query):
            raise SystemExit(f"[x] '{tenant_id}' does not look like a tenant ID (UUID)")
        looked_up, lookup = None, {"tenant": query}
    else:
        query = normalize(raw)
        looked_up, lookup = find_tenant(query, psl)
    result = {
        "query": query,
        "query_apex": None if tenant_id else psl.apex(query),
        "generated": dt.date.today().isoformat(),
        "source": "tenant.fyi",
        "in_tenant": bool(lookup and lookup.get("tenant")),
    }
    if not result["in_tenant"]:
        result.update({
            "lookup_status": (lookup or {}).get("status"),
            "live_check": (lookup or {}).get("live"),
            "tenant_id": None,
            "apex_domain_count": 0,
            "managed_apex_domains": [],
            "federated_apex_domains": [],
            "apex_domains": [],
        })
        return result

    tid = lookup["tenant"]
    meta, names, rows = tenant_domains(tid)
    active_names = [n["name"] for n in names if n.get("active")] or [n["name"] for n in names]

    apexes: dict[str, dict] = {}
    subdomains: list[str] = []
    onms: list[str] = []
    skipped_inactive = 0
    for row in rows:
        d = (row.get("domain") or "").lower().strip(".")
        if not d:
            continue
        try:  # keep everything ASCII (punycode) for the hand-off files
            d = d.encode("idna").decode("ascii")
        except Exception:
            pass
        if d.endswith(MS_SUFFIXES):
            onms.append(d)
            continue
        if not row.get("active", True) and not include_inactive:
            skipped_inactive += 1
            continue
        ap = psl.apex(d)
        if ap == d:
            apexes[d] = row
        elif ap:
            subdomains.append(d)

    sign_in_failed: list[str] = []
    info = sign_in_info(sorted(apexes), sign_in_failed)
    entries = []
    for d in sorted(apexes):
        row, si = apexes[d], info.get(d, {})
        e = {
            "domain": d,
            "sign_in": si.get("sign_in"),
            "sts": si.get("sts"),
            "active": row.get("active", True),
            "status": row.get("status"),
            # Package verdicts: an apex currently verified in the target's tenant is
            # OWNED; a former (moved/removed) one is only LIKELY until re-checked.
            # In a shared (MSP / reseller / mixed) tenant nothing is OWNED.
            "verdict": "OWNED" if row.get("active", True) and not shared_tenant else "LIKELY",
        }
        for k in ("first_seen", "last_seen"):
            if row.get(k):
                e[k] = row[k]
        entries.append(e)

    managed = [e["domain"] for e in entries if e["sign_in"] == "Managed" and e["active"]]
    federated = [e["domain"] for e in entries if e["sign_in"] == "Federated" and e["active"]]
    if managed_only:
        entries = [e for e in entries if e["sign_in"] == "Managed"]

    result.update({
        "looked_up": looked_up,
        "tenant_id": tid,
        "tenant_name": active_names[0] if active_names else None,
        "tenant_names": [n["name"] for n in names],
        "tenant_active": meta.get("active"),
        "shared_tenant": shared_tenant,
        "tenant_domain_count": meta.get("domain_count"),
        "apex_domain_count": len(entries),
        "managed_apex_domains": managed,
        "federated_apex_domains": [] if managed_only else federated,
        "apex_domains": entries,
        "subdomains_in_tenant": sorted(subdomains),
        "onmicrosoft_domains": sorted(onms),
        "inactive_domains_skipped": skipped_inactive,
        "sign_in_failed_domains": len(sign_in_failed),
        "psl": "publicsuffix.org (ICANN section)" if psl.loaded else "heuristic fallback (PSL unavailable)",
    })
    return result


def main() -> None:
    p = argparse.ArgumentParser(description="Apex domains in the Microsoft tenant behind a domain (via tenant.fyi).")
    p.add_argument("domain", nargs="?", help="domain to look up (a URL or subdomain is fine)")
    p.add_argument("--search-tenants", metavar="NAME",
                   help="instead of a domain lookup, search tenant.fyi tenants by organization name "
                        "and print the raw JSON (to find an org's other tenants); with --project or "
                        "--out the JSON is also saved as tenant-search-<name>.json")
    p.add_argument("--tenant-id", metavar="UUID",
                   help="enumerate this tenant directly instead of looking a domain up "
                        "(needs --project or --out)")
    p.add_argument("--shared-tenant", action="store_true",
                   help="the tenant is an MSP / reseller / mixed tenant: label every apex LIKELY and "
                        "remove this tenant's apexes from apexes-owned.txt (no hand-off)")
    p.add_argument("--managed-only", action="store_true",
                   help="keep only apex domains whose sign-in type is Managed (drop Federated/unknown)")
    p.add_argument("--include-inactive", action="store_true",
                   help="also include domains that have since moved out of / been removed from the tenant")
    p.add_argument("--project", default="",
                   help="project folder name under recon/ (default: the target's registrable apex)")
    p.add_argument("--out", metavar="DIR",
                   help="output directory (default recon/<project>/tenant); receives "
                        "<domain>-tenant-domains.json, <domain>-apex.txt and apexes-owned.txt")
    a = p.parse_args()

    if a.search_tenants:
        status, data = get_json("/tenants", {"q": a.search_tenants})
        if status != 200:
            raise SystemExit(f"[x] tenant search failed (http {status}): {data}")
        text = json.dumps(data, indent=2)
        print(text)
        if a.out or a.project:
            outdir = a.out or os.path.join("recon", a.project, "tenant")
            os.makedirs(outdir, exist_ok=True)
            name = re.sub(r"[^a-z0-9]+", "-", a.search_tenants.lower()).strip("-") or "query"
            spath = os.path.join(outdir, f"tenant-search-{name}.json")
            with open(spath, "w", encoding="utf-8", newline="\n") as f:
                f.write(text + "\n")
            print(f"[+] wrote {spath}", file=sys.stderr)
        return
    if a.tenant_id and not (a.project or a.out):
        p.error("--tenant-id needs --project or --out")
    if not a.domain and not a.tenant_id:
        p.error("a domain is required (or use --tenant-id UUID / --search-tenants NAME)")

    psl = PSL()
    result = build(a.domain or "", a.managed_only, a.include_inactive, psl,
                   tenant_id=a.tenant_id, shared_tenant=a.shared_tenant)
    text = json.dumps(result, indent=2)
    print(text)

    # Package layout: recon/<project>/tenant (an explicit --out always wins).
    slug = re.sub(r"[^a-z0-9.-]", "_", result["query"])
    project = a.project or re.sub(r"[^a-z0-9.-]", "_", result.get("query_apex") or result["query"])
    outdir = a.out or os.path.join("recon", project, "tenant")
    os.makedirs(outdir, exist_ok=True)
    jpath = os.path.join(outdir, f"{slug}-tenant-domains.json")
    tpath = os.path.join(outdir, f"{slug}-apex.txt")
    opath = os.path.join(outdir, "apexes-owned.txt")
    with open(jpath, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    with open(tpath, "w", encoding="ascii", errors="replace", newline="\n") as f:
        f.write("".join(e["domain"] + "\n" for e in result["apex_domains"]))
    # apexes-owned.txt: OWNED apexes only, merged with earlier runs (e.g. the
    # org's other tenants) so the apex-discovery merge sees all of them.
    owned = set()
    if os.path.exists(opath):
        with open(opath, "r", encoding="utf-8-sig", errors="replace") as f:
            owned.update(x.strip().lower() for x in f if x.strip())
    if a.shared_tenant:  # nothing from a shared tenant is handed off
        owned.difference_update(e["domain"] for e in result["apex_domains"])
    owned.update(e["domain"] for e in result["apex_domains"] if e.get("verdict") == "OWNED")
    with open(opath, "w", encoding="ascii", errors="replace", newline="\n") as f:
        f.write("".join(d + "\n" for d in sorted(owned)))
    print(f"[+] wrote {jpath}\n[+] wrote {tpath}\n[+] wrote {opath} ({len(owned)} owned apexes)",
          file=sys.stderr)


if __name__ == "__main__":
    main()
