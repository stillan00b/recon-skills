#!/usr/bin/env python3
"""
asn_recon.py - discover an organization's ASNs, attribute them with a written
conservative rule, and turn the owned ones into scan-ready CIDR lists.
Python 3 standard library only, same behaviour on Linux, macOS and Windows.

Subcommands:

  auto     : THE run. discover + corroborate + ownership rule + build in one
             process. Every stage and every source writes its own run-ledger
             entry (scripts/ledger.py) under recon/<project>/.

  discover : stages 5-7 only (candidates, corroboration, ownership rule).
  build    : stages 8-10 only (prefixes, RADB fallback, IPv4 expansion) for
             --asns, or for the OWNED ASNs in the candidates file when --asns
             is not given.

Stages (the numbers are the SKILL.md checklist numbers used in the ledger):

  5 discover     bgp.he.net name search, RIPEstat searchcomplete, seed apexes
                 (DNS -> RIPEstat network-info), known/suggested ASNs, asnmap
                 (needs PDCP_API_KEY). Run for the name and every --alias.
  6 corroborate  per candidate: RIPEstat as-overview holder, RDAP registrant,
                 PeeringDB, CAIDA AS Rank, bgp.he.net AS page.
  7 rule         OWNED only when an authoritative org name (RIPEstat holder org
                 part, RDAP registrant, CAIDA AS Rank org) equals the target
                 name or an alias after normalisation. SHARED (cloud / CDN /
                 hosting) is never range-scanned. Everything that is not OWNED
                 goes to asns-for-review.tsv with its reason.
  8 build        RIPEstat announced prefixes -> <slug>-asns.json,
                 <slug>-targets.txt, cidrs.txt, cidrs-v6.txt, skipped-prefixes.tsv
  9 RADB         route objects for every ASN that returned no prefixes.
  10 expand      <slug>-ips.txt when the collapsed IPv4 total <= --max-expand.

Output goes to recon/<project>/asn by default (<project> = --project, else the
slug of the name); an explicit --out always wins.

Examples:
  python scripts/asn_recon.py auto "Example Corp" --project examplecorp --alias "Example Holdings" --alias "AcquiredCo" --seed-asns AS64500
  python scripts/asn_recon.py build "Example Corp" --asns AS64500,AS64501 --out recon/examplecorp/asn
"""

import argparse
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SKILL = "asn-recon"
# Checklist numbers of SKILL.md; the ledger --step value starts with them.
STEP_DISCOVER = "5 discover"
STEP_CORROBORATE = "6 corroborate"
STEP_RULE = "7 ownership rule"
STEP_BUILD = "8 build"
STEP_RADB = "9 RADB fallback"
STEP_EXPAND = "10 expand IPv4"

# Browser-style prefix kept on purpose: bgp.he.net is less likely to reject it than a bare tool UA.
UA = "Mozilla/5.0 (compatible; asn-recon/1.0; authorized security recon)"
HE_SEARCH = "https://bgp.he.net/search?search%5Bsearch%5D={q}&commit=Search"
HE_AS = "https://bgp.he.net/AS{n}"
RIPE = "https://stat.ripe.net/data"
RIPE_OVERVIEW = RIPE + "/as-overview/data.json?resource=AS{n}"
RIPE_PREFIXES = RIPE + "/announced-prefixes/data.json?resource=AS{n}"
RIPE_SEARCH = RIPE + "/searchcomplete/data.json?resource={q}"
RIPE_NETINFO = RIPE + "/network-info/data.json?resource={ip}"
RDAP_AUTNUM = "https://rdap.org/autnum/{n}"
PEERINGDB_NET = "https://www.peeringdb.com/api/net?asn__in={q}"
CAIDA_ASN = "https://api.asrank.caida.org/v2/restful/asns/{n}"
RADB_HOST = "whois.radb.net"
ASNMAP_INSTALL = "go install -v github.com/projectdiscovery/asnmap/cmd/asnmap@latest"

# Shared infrastructure. An org name showing up inside one of these is a hosting
# relationship, not an allocation: range-scanning them means scanning other tenants.
SHARED = re.compile(
    r"\b(amazon|aws|google|microsoft|azure|cloudflare|akamai|fastly|digitalocean|"
    r"linode|ovh|hetzner|godaddy|squarespace|wix|shopify|oracle|alibaba|tencent|"
    r"leaseweb|rackspace|equinix|vultr|incapsula|imperva|stackpath|edgecast|"
    r"limelight|cdn77|zscaler)\b",
    re.I,
)

# Legal-form words dropped from the END of an org name before comparing.
LEGAL = {"inc", "incorporated", "llc", "ltd", "limited", "corp", "corporation", "co",
         "company", "plc", "gmbh", "ag", "sa", "sas", "srl", "bv", "nv", "ab", "as", "oy",
         "pty", "pte", "lp", "llp", "kg", "spa", "sarl", "kk"}

_cache = {}


class NotFound(RuntimeError):
    """HTTP 404: the service answered, it just has no record."""


# ---------------------------------------------------------------- http helpers
def _get(url, tries=3, timeout=30, accept=None):
    if url in _cache:
        return _cache[url]
    last = None
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8", "replace")
                _cache[url] = body
                return body
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(url)
            last = e
            time.sleep((6 if e.code == 429 else 1.5) * (i + 1))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("GET failed after {} tries: {} ({})".format(tries, url, last))


def _get_json(url, **kw):
    return json.loads(_get(url, **kw))


def _warn(msg):
    sys.stderr.write("[warn] {}\n".format(msg))


def _unescape(s):
    return (s.replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"')
             .replace("&lt;", "<").replace("&gt;", ">")).strip()


def is_shared(*texts):
    return any(t and SHARED.search(t) for t in texts)


class Src:
    """Per-source bookkeeping, turned into one ledger entry per source."""

    def __init__(self, tool):
        self.tool = tool
        self.ok = 0
        self.err = 0
        self.streak = 0
        self.last = ""
        self.count = 0
        self.skip_reason = ""

    @property
    def dead(self):
        # Three consecutive failures: stop hammering a source that is down.
        return self.streak >= 3

    def good(self, n=0):
        self.ok += 1
        self.streak = 0
        self.count += n

    def bad(self, e, quiet=False):
        self.err += 1
        self.streak += 1
        self.last = str(e)[:200]
        if not quiet:
            _warn("{}: {}".format(self.tool, self.last))

    def skipped(self):
        """A lookup not attempted because the source is dead."""
        self.err += 1

    def entry(self):
        """-> (status, reason, count)"""
        if self.skip_reason:
            return "not-performed", self.skip_reason, None
        if self.ok == 0 and self.err == 0:
            return "not-performed", "nothing to look up", None
        if self.ok == 0:
            return "failed", "all {} lookups failed: {}".format(self.err, self.last), None
        reason = ""
        if self.err:
            reason = "{} of {} lookups failed: {}".format(self.err, self.ok + self.err, self.last)
        return "done", reason, self.count


class Ledger:
    """Collects entries and appends them through the sibling scripts/ledger.py."""

    def __init__(self, project_dir, target):
        self.project_dir = project_dir
        self.target = target
        self.entries = []
        self.script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger.py")

    def add(self, step, tool, status, reason="", outputs=(), count=None):
        self.entries.append({"step": step, "tool": tool, "status": status,
                             "reason": reason, "outputs": list(outputs), "count": count})

    def add_src(self, step, src, outputs=()):
        status, reason, count = src.entry()
        self.add(step, src.tool, status, reason, outputs if status == "done" else (), count)

    def flush(self):
        entries, self.entries = self.entries, []
        for e in entries:
            status, reason = e["status"], e["reason"]
            missing = [p for p in e["outputs"] if not os.path.exists(p)]
            if status == "done" and missing:
                status, reason = "failed", "output file missing: " + ", ".join(missing)
            cmd = [sys.executable, "-B", self.script, "--project-dir", self.project_dir,
                   "--skill", SKILL, "--target", self.target, "--step", e["step"],
                   "--tool", e["tool"], "--status", status]
            if reason:
                cmd += ["--reason", reason[:600]]
            if e["count"] is not None and status == "done":
                cmd += ["--count", str(e["count"])]
            if e["outputs"]:
                cmd += ["--outputs"] + e["outputs"]
            try:
                r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   stdin=subprocess.DEVNULL, timeout=60)
                if r.returncode != 0:
                    raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[-300:])
                tail = " count={}".format(e["count"]) if e["count"] is not None else ""
                print("[ledger] {:<13} {} | {}{}{}".format(
                    status, e["step"], e["tool"], tail,
                    " | " + reason if reason else ""))
                if status in ("failed", "not-performed"):
                    print("NOT PERFORMED: {} / {} / {}: {}".format(
                        SKILL, e["step"], e["tool"], reason))
            except Exception as ex:
                _warn("ledger entry NOT written ({}); log it by hand: step='{}' tool='{}' "
                      "status={} reason='{}'".format(ex, e["step"], e["tool"], status, reason))


# ---------------------------------------------------------------- discovery
HE_ROW = re.compile(
    r'<tr>\s*<td><a href="/AS(\d+)">AS\d+</a></td>\s*<td>ASN</td>\s*<td>(.*?)</td>\s*</tr>',
    re.S,
)
HE_TITLE = re.compile(r"<title>\s*AS(\d+)\s+(.*?)\s*-\s*bgp\.he\.net\s*</title>", re.S | re.I)


def he_search(name):
    """bgp.he.net freeform search -> {asn:int -> he_description}. Raises on failure."""
    out = {}
    html = _get(HE_SEARCH.format(q=urllib.parse.quote(name)))
    for m in HE_ROW.finditer(html):
        out[int(m.group(1))] = _unescape(re.sub(r"<.*?>", "", m.group(2)))
    return out


def he_as_name(asn):
    """bgp.he.net AS page title -> description. Raises when the page has no AS title."""
    html = _get(HE_AS.format(n=asn))
    m = HE_TITLE.search(html)
    if not m or int(m.group(1)) != asn:
        raise RuntimeError("no AS title in bgp.he.net/AS{} response (bot challenge?)".format(asn))
    return _unescape(m.group(2))


def ripe_name_search(name):
    """RIPEstat searchcomplete -> {asn:int -> description} (fuzzy). Raises on failure."""
    out = {}
    data = _get_json(RIPE_SEARCH.format(q=urllib.parse.quote(name)))
    for cat in data.get("data", {}).get("categories", []):
        if cat.get("category") != "ASNs":
            continue
        for s in cat.get("suggestions", []):
            m = re.search(r"AS?(\d+)", str(s.get("value", "")), re.I)
            if m:
                out[int(m.group(1))] = s.get("description", "") or ""
    return out


def resolve_ipv4(host, limit=3):
    try:
        infos = socket.getaddrinfo(host, None, socket.AF_INET)
    except OSError as e:
        _warn("could not resolve seed {}: {}".format(host, e))
        return []
    ips = []
    for info in infos:
        ip = info[4][0]
        if ip not in ips:
            ips.append(ip)
    return ips[:limit]


def seed_lookup(domains, src):
    """Seed apex domains -> {asn:int -> 'seed:<domain> (<ip>)'} via RIPEstat network-info.
    Usually returns the CDN/host in front of the site, which is why it is labelled."""
    out, unresolved = {}, 0
    for dom in domains:
        ips = resolve_ipv4(dom)
        if not ips:
            unresolved += 1
            continue
        for ip in ips:
            if src.dead:
                src.skipped()
                continue
            try:
                d = _get_json(RIPE_NETINFO.format(ip=ip)).get("data", {})
            except NotFound:
                src.good()
                continue
            except Exception as e:
                src.bad(e)
                continue
            src.good()
            for a in d.get("asns", []) or []:
                m = re.search(r"(\d+)", str(a))
                if m:
                    out.setdefault(int(m.group(1)), "seed:{} ({})".format(dom, ip))
    src.count = len(out)
    if domains and unresolved == len(domains):
        src.skip_reason = "none of the {} seed apexes resolved to an IPv4 address".format(len(domains))
    return out, unresolved


def find_asnmap(project_dir):
    exe = "asnmap.exe" if os.name == "nt" else "asnmap"
    home = os.path.expanduser("~")
    cands = [os.environ.get("ASNMAP_BIN"), shutil.which("asnmap")]
    if os.environ.get("GOPATH"):
        cands.append(os.path.join(os.environ["GOPATH"].split(os.pathsep)[0], "bin", exe))
    cands += [os.path.join(home, "go", "bin", exe),
              os.path.join(project_dir, ".tools", exe),
              os.path.join(home, ".local", "bin", exe)]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def asnmap_run(binpath, flag, value, timeout=180):
    """asnmap <flag> <value> -json -silent -> {asn:int -> as_name}. Raises on failure."""
    r = subprocess.run([binpath, flag, value, "-json", "-silent"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    text = r.stdout.decode("utf-8", "replace")
    out = {}
    for line in text.splitlines():
        m = re.search(r'"as_number"\s*:\s*"?(?:AS)?(\d+)', line, re.I)
        if not m:
            continue
        n = re.search(r'"as_name"\s*:\s*"([^"]*)"', line)
        out[int(m.group(1))] = n.group(1) if n else ""
    if r.returncode != 0 and not out:
        raise RuntimeError("asnmap exit {}: {}".format(
            r.returncode, r.stderr.decode("utf-8", "replace").strip()[-200:]))
    return out


def asnmap_lookup(names, seeds, project_dir, src):
    """-> ({asn -> as_name}, {asn -> source label})."""
    found, labels = {}, {}
    binpath = find_asnmap(project_dir)
    if not os.environ.get("PDCP_API_KEY"):
        src.skip_reason = "PDCP_API_KEY not set" + ("" if binpath else " (and asnmap binary not found)")
        return found, labels
    if not binpath:
        src.skip_reason = ("asnmap binary not found (ASNMAP_BIN, PATH, GOPATH/bin, ~/go/bin, "
                           "<project>/.tools, ~/.local/bin); install: " + ASNMAP_INSTALL)
        return found, labels
    jobs = [("-org", n, "asnmap-org") for n in names]
    for i in range(0, len(seeds), 50):
        jobs.append(("-d", ",".join(seeds[i:i + 50]), "asnmap-domain"))
    for flag, value, label in jobs:
        if src.dead:
            src.skipped()
            continue
        try:
            got = asnmap_run(binpath, flag, value)
        except Exception as e:
            src.bad(e)
            continue
        src.good()
        for asn, nm in got.items():
            found.setdefault(asn, nm)
            labels.setdefault(asn, label)
    src.count = len(found)
    return found, labels


def discover(names, seeds, seed_asns, project_dir, seed_note=""):
    """Stage 5. -> (candidates, [Src ...])."""
    s_he, s_ripe = Src("bgp.he.net-search"), Src("ripestat-searchcomplete")
    s_seed, s_known, s_map = Src("seed-apexes"), Src("known-asns"), Src("asnmap")
    he, ripe = {}, {}
    for nm in names:
        try:
            he.update(he_search(nm))
            s_he.good()
        except Exception as e:
            s_he.bad(e)
        try:
            ripe.update(ripe_name_search(nm))
            s_ripe.good()
        except Exception as e:
            s_ripe.bad(e)
    s_he.count, s_ripe.count = len(he), len(ripe)

    if seeds:
        seed_hits, _ = seed_lookup(seeds, s_seed)
    else:
        seed_hits = {}
        s_seed.skip_reason = seed_note or "no seed apexes given"

    known = set(seed_asns)
    if known:
        s_known.good(len(known))
    else:
        s_known.skip_reason = "no known or suggested ASNs supplied (--seed-asns empty)"

    amap, amap_labels = asnmap_lookup(names, seeds, project_dir, s_map)

    cands = []
    for asn in sorted(set(he) | set(ripe) | set(seed_hits) | known | set(amap)):
        sources = []
        if asn in he:
            sources.append("bgp.he.net")
        if asn in ripe:
            sources.append("ripestat-search")
        if asn in seed_hits:
            sources.append(seed_hits[asn])
        if asn in known:
            sources.append("seed-asn")
        if asn in amap:
            sources.append(amap_labels[asn])
        cands.append({
            "asn": "AS{}".format(asn),
            "asn_number": asn,
            "he_description": he.get(asn, ""),
            "ripe_search_description": ripe.get(asn, ""),
            "asnmap_name": amap.get(asn, ""),
            "sources": sources,
            "ripe_fuzzy_only": sources == ["ripestat-search"],
        })
    return cands, [s_he, s_ripe, s_seed, s_known, s_map]


# ---------------------------------------------------------------- corroboration
def ripe_overview(asn):
    """-> (holder_str, announced_bool). Raises on failure."""
    d = _get_json(RIPE_OVERVIEW.format(n=asn)).get("data", {})
    return d.get("holder", "") or "", bool(d.get("announced"))


def _vcard_fn(entity):
    arr = entity.get("vcardArray") or []
    for item in (arr[1] if len(arr) > 1 and isinstance(arr[1], list) else []):
        if isinstance(item, list) and len(item) >= 4 and item[0] == "fn":
            return str(item[3] or "").strip()
    return ""


def rdap_autnum(asn):
    """RDAP (rdap.org bootstrap -> the RIR) -> (as_name, [registrant org names]). Raises on failure."""
    d = _get_json(RDAP_AUTNUM.format(n=asn), accept="application/rdap+json, application/json")
    orgs = []
    for e in d.get("entities") or []:
        if "registrant" in (e.get("roles") or []):
            fn = _vcard_fn(e)
            if fn and fn not in orgs:
                orgs.append(fn)
    return str(d.get("name") or ""), orgs


def caida_asn(asn):
    """CAIDA AS Rank -> (org_name, as_name, country_iso). Raises on failure."""
    d = (_get_json(CAIDA_ASN.format(n=asn)).get("data") or {}).get("asn") or {}
    org = (d.get("organization") or {}).get("orgName") or ""
    return org, d.get("asnName") or "", (d.get("country") or {}).get("iso") or ""


def peeringdb_names(asns, src):
    """PeeringDB net records, batched -> {asn -> (name, aka)}."""
    out = {}
    for i in range(0, len(asns), 50):
        if src.dead:
            src.skipped()
            continue
        try:
            d = _get_json(PEERINGDB_NET.format(q=",".join(str(a) for a in asns[i:i + 50])))
        except NotFound:
            src.good()
            continue
        except Exception as e:
            src.bad(e)
            continue
        src.good()
        for rec in d.get("data") or []:
            try:
                out[int(rec.get("asn"))] = (rec.get("name") or "", rec.get("aka") or "")
            except (TypeError, ValueError):
                continue
    src.count = len(out)
    return out


def _lookup(src, fn, asn, empty):
    """Run one per-ASN lookup with dead-source and 404 handling. -> (value, got_record)."""
    if src.dead:
        src.skipped()
        return empty, False
    try:
        val = fn(asn)
    except NotFound:
        src.good()
        return empty, False
    except Exception as e:
        src.bad(e)
        return empty, False
    src.good()
    return val, True


def corroborate(cands):
    """Stage 6. Adds holder/org evidence to every candidate in place. -> [Src ...]."""
    s_ripe, s_rdap = Src("ripestat-as-overview"), Src("rdap")
    s_pdb, s_caida, s_he = Src("peeringdb"), Src("caida-asrank"), Src("bgp.he.net-as-page")
    srcs = [s_ripe, s_rdap, s_pdb, s_caida, s_he]
    if not cands:
        for s in srcs:
            s.skip_reason = "discover returned 0 candidates"
        return srcs
    pdb = peeringdb_names([c["asn_number"] for c in cands], s_pdb)
    for c in cands:
        asn = c["asn_number"]
        (holder, announced), got = _lookup(s_ripe, ripe_overview, asn, ("", False))
        if got and holder:
            s_ripe.count += 1
        (rdap_name, rdap_orgs), got = _lookup(s_rdap, rdap_autnum, asn, ("", []))
        if got and (rdap_name or rdap_orgs):
            s_rdap.count += 1
        (c_org, c_name, c_cc), got = _lookup(s_caida, caida_asn, asn, ("", "", ""))
        if got and (c_org or c_name):
            s_caida.count += 1
        if c["he_description"]:
            s_he.good(1)  # already named by the bgp.he.net search listing
        else:
            desc, got = _lookup(s_he, he_as_name, asn, "")
            if got and desc:
                c["he_description"] = desc
                s_he.count += 1
        p_name, p_aka = pdb.get(asn, ("", ""))
        c.update({
            "ripe_holder": holder, "announced": announced,
            "rdap_name": rdap_name, "rdap_registrants": rdap_orgs,
            "caida_org": c_org, "caida_as_name": c_name, "country": c_cc,
            "peeringdb_name": p_name, "peeringdb_aka": p_aka,
        })
        c["shared"] = is_shared(holder, c["he_description"], c["ripe_search_description"],
                                rdap_name, c_org, c_name, p_name, c["asnmap_name"], *rdap_orgs)
        time.sleep(0.2)
    return srcs


# ---------------------------------------------------------------- ownership rule
def norm_org(s):
    """'Example Corp, Inc. (EXCORP)' -> 'example corp'."""
    toks = re.findall(r"[a-z0-9]+", re.sub(r"\([^)]*\)", " ", (s or "").lower()))
    if toks and toks[0] == "the":
        toks = toks[1:]
    while len(toks) > 1 and toks[-1] in LEGAL:
        toks.pop()
    return " ".join(toks)


def holder_parts(holder):
    """RIPEstat holder -> (as_name_handle, [org-name variants])."""
    holder = (holder or "").strip()
    if not holder:
        return "", []
    if " - " in holder:
        handle, org = holder.split(" - ", 1)
        return handle.strip(), [org.strip()]
    toks = holder.split(None, 1)
    if len(toks) == 1:
        return toks[0], []
    return toks[0], [holder, toks[1].strip()]


def _contains(a, b):
    """Whole-word phrase containment either way (shorter side >= 3 chars)."""
    if not a or not b or a == b:
        return False
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 3 and " {} ".format(short) in " {} ".format(long_)


def decide(c, targets):
    """Apply the ownership rule to one corroborated candidate.
    targets: {normalised name -> name as given}. -> (verdict, reason)."""
    handle, orgs = holder_parts(c.get("ripe_holder", ""))
    auth = [("RIPEstat holder", o) for o in orgs]
    auth += [("RDAP registrant", o) for o in c.get("rdap_registrants", [])]
    if c.get("caida_org"):
        auth.append(("CAIDA AS Rank org", c["caida_org"]))
    supp = [("RIPEstat AS name", handle), ("RDAP AS name", c.get("rdap_name", "")),
            ("CAIDA AS name", c.get("caida_as_name", "")),
            ("PeeringDB name", c.get("peeringdb_name", "")),
            ("PeeringDB aka", c.get("peeringdb_aka", "")),
            ("bgp.he.net description", c.get("he_description", "")),
            ("asnmap AS name", c.get("asnmap_name", ""))]
    supp = [(k, v) for k, v in supp if v]
    shown = c.get("ripe_holder") or (auth[0][1] if auth else "") or (supp[0][1] if supp else "")

    if c.get("shared"):
        return "SHARED", ("shared cloud/CDN/hosting infrastructure ('{}') - never range-scanned"
                          .format(shown))
    for label, name in auth:
        n = norm_org(name)
        if n in targets:
            return "OWNED", "{} '{}' equals '{}'".format(label, name, targets[n])
    if not auth and not supp:
        return "LIKELY", "no holder data could be retrieved from any source; cannot attribute"
    for label, name in supp:
        n = norm_org(name)
        if n in targets:
            return "LIKELY", ("only the non-authoritative {} '{}' equals '{}'; no authoritative "
                              "org name matches (holder '{}')".format(label, name, targets[n], shown))
    for label, name in auth + supp:
        n = norm_org(name)
        for t, orig in targets.items():
            if _contains(n, t):
                return "LIKELY", ("{} '{}' contains but does not equal '{}' (subsidiary, former "
                                  "name or a different org)".format(label, name, orig))
    extra = " (operator-supplied ASN)" if "seed-asn" in c.get("sources", []) else ""
    return "UNRELATED", "holder '{}' does not match the target or any alias{}".format(shown, extra)


def apply_rule(cands, names):
    targets = {}
    for nm in names:
        n = norm_org(nm)
        if n:
            targets.setdefault(n, nm)
    for c in cands:
        c["verdict"], c["reason"] = decide(c, targets)
    return [c for c in cands if c["verdict"] == "OWNED"]


# ---------------------------------------------------------------- prefixes
def ripe_prefixes(asn):
    """Announced prefixes for an ASN -> (set of IPv4 nets, set of IPv6 nets)."""
    v4, v6 = set(), set()
    d = _get_json(RIPE_PREFIXES.format(n=asn)).get("data", {})
    for p in d.get("prefixes", []):
        try:
            net = ipaddress.ip_network(p.get("prefix", ""), strict=False)
        except ValueError:
            continue
        (v4 if net.version == 4 else v6).add(net)
    return v4, v6


def radb_prefixes(asn, timeout=30):
    """RADB route objects for an ASN via a raw whois query on TCP/43 (no whois client
    needed). Registered routes, not necessarily announced: lower confidence. Raises OSError."""
    v4, v6 = set(), set()
    with socket.create_connection((RADB_HOST, 43), timeout=timeout) as s:
        s.sendall("-i origin AS{}\r\n".format(asn).encode())
        chunks = []
        while True:
            b = s.recv(65536)
            if not b:
                break
            chunks.append(b)
    text = b"".join(chunks).decode("utf-8", "replace")
    for line in text.splitlines():
        m = re.match(r"^(route6?):\s*(\S+)", line, re.I)
        if not m:
            continue
        try:
            net = ipaddress.ip_network(m.group(2), strict=False)
        except ValueError:
            continue
        (v4 if net.version == 4 else v6).add(net)
    return v4, v6


def _sort(nets):
    return sorted(nets, key=lambda n: (int(n.network_address), n.prefixlen))


def parse_asn_list(s):
    seen, uniq = set(), []
    for tok in re.split(r"[\s,]+", (s or "").strip()):
        m = re.search(r"(\d+)", tok)
        if m:
            a = int(m.group(1))
            if a not in seen:
                seen.add(a)
                uniq.append(a)
    return uniq


def parse_justify(items):
    out = {}
    for it in items or []:
        if "=" not in it:
            _warn("ignoring --justify '{}' (expected ASN=reason)".format(it))
            continue
        k, v = it.split("=", 1)
        m = re.search(r"(\d+)", k)
        if m:
            out[int(m.group(1))] = v.strip()
    return out


def load_candidates(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {c["asn_number"]: c for c in data.get("candidates", [])}
    except (OSError, ValueError, KeyError):
        return {}


def build(name, asn_numbers, max_expand=262144, max_hosts=65536, sources=None, justify=None):
    """Stages 8-10. -> (result, merged_v4, v6, skipped, shared_rows, [s_prefix, s_radb])."""
    sources = sources or {}
    justify = justify or {}
    s_pfx, s_radb = Src("ripestat-announced-prefixes"), Src("radb-whois")
    asn_records, all_v4, all_v6, skipped, shared_rows = [], [], set(), [], []
    radb_needed = 0
    for asn in asn_numbers:
        cand = sources.get(asn, {})
        try:
            holder, announced = ripe_overview(asn)
        except Exception as e:
            _warn("RIPE overview AS{} failed: {}".format(asn, e))
            holder, announced = cand.get("ripe_holder", ""), bool(cand.get("announced"))
        shared = bool(cand.get("shared")) or is_shared(holder, cand.get("he_description", ""))
        rec = {
            "asn": "AS{}".format(asn),
            "asn_number": asn,
            "holder": holder,
            "announced": announced,
            "shared": shared,
            "source": ", ".join(cand.get("sources", [])) or "user-supplied",
            "justification": justify.get(asn) or cand.get("reason", ""),
            "prefix_source": "none",
        }
        if shared:
            rec.update({"excluded": True,
                        "excluded_reason": "shared infrastructure - never range-scanned",
                        "ipv4_prefix_count": 0, "ipv4_address_count": 0,
                        "ipv4_prefixes": [], "ipv6_prefix_count": 0})
            asn_records.append(rec)
            shared_rows.append({"asn": rec["asn"], "verdict": "SHARED",
                                "reason": "shared cloud/CDN/hosting infrastructure ('{}') - "
                                          "never range-scanned".format(holder),
                                "ripe_holder": holder, "sources": cand.get("sources", [])
                                or ["user-supplied"]})
            continue

        try:
            v4, v6 = ripe_prefixes(asn)
            s_pfx.good(len(v4) + len(v6))
            prefix_source = "ripestat" if (v4 or v6) else "none"
        except Exception as e:
            s_pfx.bad(e)
            v4, v6, prefix_source = set(), set(), "none"
        if not v4 and not v6:
            # Objective trigger for the RADB fallback: this ASN returned no prefixes.
            radb_needed += 1
            try:
                v4, v6 = radb_prefixes(asn)
                s_radb.good(len(v4) + len(v6))
                if v4 or v6:
                    prefix_source = "radb"
            except OSError as e:
                s_radb.bad(e)
        rec["prefix_source"] = prefix_source

        kept = []
        for n in _sort(v4):
            if n.num_addresses > max_hosts:
                skipped.append({"asn": "AS{}".format(asn), "prefix": str(n),
                                "num_addresses": n.num_addresses,
                                "reason": "too wide (> {})".format(max_hosts)})
            else:
                kept.append(n)
        all_v4.extend(kept)
        all_v6.update(v6)
        rec.update({
            "ipv4_prefix_count": len(kept),
            "ipv4_address_count": sum(n.num_addresses for n in kept),
            "ipv4_prefixes": [{"prefix": str(n), "num_addresses": n.num_addresses} for n in kept],
            "ipv6_prefix_count": len(v6),
        })
        asn_records.append(rec)

    if not asn_numbers:
        s_pfx.skip_reason = "no OWNED ASNs to build (see asns-for-review.tsv)"
    elif s_pfx.ok == 0 and s_pfx.err == 0:
        s_pfx.skip_reason = "every ASN passed to build is SHARED (never range-scanned)"
    if radb_needed == 0:
        s_radb.skip_reason = ("no ASN to build" if s_pfx.skip_reason else
                              "every built ASN returned prefixes from RIPEstat")

    # Collapse overlaps across ASNs for an accurate, non-double-counted total.
    merged = list(ipaddress.collapse_addresses(all_v4))
    total = sum(n.num_addresses for n in merged)
    result = {
        "target": name,
        "generated": time.strftime("%Y-%m-%d"),
        "source": "bgp.he.net + RIPEstat + asnmap (discovery), RIPEstat/RDAP/CAIDA/PeeringDB "
                  "(holder), RIPEstat announced prefixes + RADB fallback",
        "asn_count": len(asn_records),
        "ipv4_prefix_count": sum(r["ipv4_prefix_count"] for r in asn_records),
        "ipv4_address_count_total": total,
        "max_hosts_per_prefix": max_hosts,
        "skipped_prefixes": skipped,
        "asns": asn_records,
        "max_expand": max_expand,
    }
    if total > max_expand:
        result["expanded"] = False
        result["expand_note"] = ("IPv4 total {} > --max-expand {}: flat IP list not written; "
                                 "scan the CIDRs in the targets file directly".format(total, max_expand))
    else:
        result["expanded"] = True
    return result, merged, _sort(all_v6), skipped, shared_rows, [s_pfx, s_radb]


# ---------------------------------------------------------------- output
def _write_lines(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for line in lines:
            f.write(str(line) + "\n")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-") or "target"


REVIEW_COLS = ["asn", "verdict", "reason", "ripe_holder", "rdap_registrants", "caida_org",
               "peeringdb_name", "he_description", "country", "sources"]


def _cell(v):
    if isinstance(v, (list, tuple)):
        v = "; ".join(str(x) for x in v)
    return re.sub(r"[\t\r\n]+", " ", str(v if v is not None else "")).strip()


def write_review(path, rows, keep_existing=False):
    """asns-for-review.tsv: every ASN that is not OWNED, with its reason."""
    lines = {}
    if keep_existing and os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as f:
            for ln in f.read().splitlines()[1:]:
                if ln.strip():
                    lines[ln.split("\t", 1)[0]] = ln
    for r in rows:
        lines[r["asn"]] = "\t".join(_cell(r.get(k, "")) for k in REVIEW_COLS)
    ordered = sorted(lines.items(), key=lambda kv: int(re.sub(r"\D", "", kv[0]) or 0))
    _write_lines(path, ["\t".join(REVIEW_COLS)] + [v for _, v in ordered])
    return len(ordered)


def print_candidates(name, cands):
    print("\nCandidate ASNs for '{}' (verdict by the ownership rule):\n".format(name))
    print("{:<10} {:<9} {:<3} {:<34} {:<28} {}".format(
        "ASN", "verdict", "ann", "RIPE holder", "RDAP / CAIDA org", "sources"))
    print("-" * 118)
    for c in cands:
        org = "; ".join(c.get("rdap_registrants") or []) or c.get("caida_org", "")
        print("{:<10} {:<9} {:<3} {:<34} {:<28} {}".format(
            c["asn"], c.get("verdict", ""), "Y" if c.get("announced") else "-",
            (c.get("ripe_holder") or "")[:34], (org or "")[:28], ", ".join(c["sources"])))


def write_discover(out, sl, name, names, cands):
    path = os.path.join(out, sl + "-asn-candidates.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"target": name, "names_matched": names,
                   "generated": time.strftime("%Y-%m-%d"),
                   "rule": "OWNED only when the RIPEstat holder org part, an RDAP registrant or "
                           "the CAIDA AS Rank org equals the target name or an alias after "
                           "normalisation; SHARED is never range-scanned",
                   "candidates": cands}, f, indent=2)
    return path


def write_build(out, sl, result, merged, v6, skipped, cidrs_name):
    base = os.path.join(out, sl)
    paths = {"json": base + "-asns.json", "targets": base + "-targets.txt",
             "cidrs": os.path.join(out, cidrs_name),
             "cidrs6": os.path.join(out, "cidrs-v6.txt"),
             "skipped": os.path.join(out, "skipped-prefixes.tsv")}
    if result.get("expanded"):
        paths["ips"] = base + "-ips.txt"
        result["ipv4_address_file"] = os.path.basename(paths["ips"])
        with open(paths["ips"], "w", encoding="utf-8", newline="\n") as f:
            for n in merged:
                for ip in n:
                    f.write(str(ip) + "\n")
    with open(paths["json"], "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    _write_lines(paths["targets"], merged)
    _write_lines(paths["cidrs"], merged)
    _write_lines(paths["cidrs6"], v6)
    _write_lines(paths["skipped"], ["asn\tprefix\thosts\treason"] + [
        "{}\t{}\t{}\t{}".format(s["asn"], s["prefix"], s["num_addresses"], s["reason"])
        for s in skipped])
    return paths


def report_build(result, paths, v6):
    excluded = [r["asn"] for r in result["asns"] if r.get("excluded")]
    print("\nASNs: {}  IPv4 prefixes: {}  IPv4 addresses (deduped): {}  IPv6 prefixes: {}".format(
        result["asn_count"], result["ipv4_prefix_count"],
        result["ipv4_address_count_total"], len(v6)))
    if excluded:
        print("Excluded as SHARED (never range-scanned): {}".format(", ".join(excluded)))
    if result["skipped_prefixes"]:
        print("Skipped {} over-wide prefixes -> {}".format(
            len(result["skipped_prefixes"]), paths["skipped"]))
    print("JSON     -> {}".format(paths["json"]))
    print("Targets  -> {} (CIDRs, feed to nmap/masscan -iL)".format(paths["targets"]))
    print("cidrs    -> {} (same content; cert-recon input)".format(paths["cidrs"]))
    print("IPv6     -> {} (kept separate; never mix into IPv4 scans)".format(paths["cidrs6"]))
    if "ips" in paths:
        print("IPs      -> {}".format(paths["ips"]))
    elif result.get("expand_note"):
        print("[!] " + result["expand_note"])


def _split(s):
    return [x.strip() for x in re.split(r"[\s,]+", s or "") if x.strip()]


def read_list_file(path):
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for ln in f:
            ln = ln.split("#", 1)[0].strip()
            if ln and ln not in out:
                out.append(ln)
    return out


# ---------------------------------------------------------------- stages
def stage_discover(args, sl, names, ledger):
    seeds = _split(args.seed)
    seed_file = args.seed_file or os.path.join(args.project_dir, "apex", "apexes-all-owned.txt")
    seed_note = ""
    if os.path.isfile(seed_file):
        for s in read_list_file(seed_file):
            if s not in seeds:
                seeds.append(s)
    elif not seeds:
        seed_note = "no seed apexes: {} does not exist and --seed was not given".format(
            seed_file.replace("\\", "/"))
    dropped = max(0, len(seeds) - args.max_seeds)
    seeds = seeds[:args.max_seeds]
    known = parse_asn_list(args.seed_asns)
    asn_file = args.seed_asns_file or os.path.join(args.out, "suggested-asns.txt")
    if os.path.isfile(asn_file):
        for a in parse_asn_list(" ".join(read_list_file(asn_file))):
            if a not in known:
                known.append(a)

    cands, d_srcs = discover(names, seeds, known, args.project_dir, seed_note)
    c_srcs = corroborate(cands)
    owned = apply_rule(cands, names)
    print_candidates(args.name, cands)
    cpath = write_discover(args.out, sl, args.name, names, cands)
    rpath = os.path.join(args.out, "asns-for-review.tsv")
    review = [c for c in cands if c["verdict"] != "OWNED"]
    write_review(rpath, review)
    print("\n{} candidates ({} OWNED, {} for review) -> {}\nreview list -> {}".format(
        len(cands), len(owned), len(review), cpath, rpath))

    for s in d_srcs:
        status, reason, count = s.entry()
        if s.tool == "seed-apexes" and dropped:
            reason = (reason + "; " if reason else "") + \
                "{} seed apexes beyond --max-seeds {} not looked up".format(dropped, args.max_seeds)
        ledger.add(STEP_DISCOVER, s.tool, status, reason,
                   [cpath] if status == "done" else [], count)
    ledger.add(STEP_DISCOVER, "asn_recon.py", "done", "", [cpath], len(cands))
    for s in c_srcs:
        ledger.add_src(STEP_CORROBORATE, s, [cpath])
    if cands:
        ledger.add(STEP_CORROBORATE, "asn_recon.py", "done", "", [cpath], len(cands))
    else:
        ledger.add(STEP_CORROBORATE, "asn_recon.py", "not-performed",
                   "discover returned 0 candidates")
    ledger.add(STEP_RULE, "ownership-rule", "done", "", [cpath], len(owned))
    summary = "; ".join("{} {}".format(c["asn"], c["verdict"]) for c in review)
    ledger.add(STEP_RULE, "asns-for-review.tsv", "done",
               ("left out of the build: " + summary) if summary else "", [rpath], len(review))
    return cands, owned


def stage_build(args, sl, asns, sources, justify, attribution, ledger):
    result, merged, v6, skipped, shared_rows, (s_pfx, s_radb) = build(
        args.name, asns, args.max_expand, args.max_hosts, sources, justify)
    result["attribution"] = attribution
    paths = write_build(args.out, sl, result, merged, v6, skipped, args.cidrs_name)
    rpath = os.path.join(args.out, "asns-for-review.tsv")
    if shared_rows or not os.path.isfile(rpath):
        write_review(rpath, shared_rows, keep_existing=True)
    report_build(result, paths, v6)

    files = [paths["json"], paths["targets"], paths["cidrs"], paths["cidrs6"], paths["skipped"]]
    ledger.add_src(STEP_BUILD, s_pfx, [paths["json"]])
    ledger.add(STEP_BUILD, "asn_recon.py", "done",
               "{} over-wide prefixes in skipped-prefixes.tsv".format(len(skipped)) if skipped else "",
               files, len(merged))
    ledger.add_src(STEP_RADB, s_radb, [paths["json"]])
    if result["expanded"]:
        ledger.add(STEP_EXPAND, "asn_recon.py", "done", "", [paths["ips"]],
                   result["ipv4_address_count_total"])
    else:
        ledger.add(STEP_EXPAND, "asn_recon.py", "not-performed", result["expand_note"])


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(
        description="Discover an organization's ASNs, attribute them with a conservative "
                    "holder-name rule and build its IPv4/IPv6 space (RIPEstat, bgp.he.net, RDAP, "
                    "PeeringDB, CAIDA AS Rank, asnmap, RADB). Writes run-ledger entries itself.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("name", help="organization name, e.g. \"Example Corp\"")
        p.add_argument("--project", default="",
                       help="project folder name under recon/ (default: slug of the name)")
        p.add_argument("--out", default=None,
                       help="output directory, created if missing (default recon/<project>/asn)")
        p.add_argument("--project-dir", default=None,
                       help="project folder holding run-ledger.jsonl and apex/ "
                            "(default: parent of the output directory)")

    def common_discover(p):
        p.add_argument("--alias", action="append", default=[], metavar="NAME",
                       help="former/legal name or acquired entity that also counts as the "
                            "target (repeatable); searched and matched like the name")
        p.add_argument("--seed", default="", help="comma list of known apex domains to pivot from")
        p.add_argument("--seed-file", default=None,
                       help="file with one apex per line "
                            "(default <project-dir>/apex/apexes-all-owned.txt when it exists)")
        p.add_argument("--max-seeds", type=int, default=300,
                       help="look up at most this many seed apexes (default 300)")
        p.add_argument("--seed-asns", default="", help="comma list of known / suggested ASNs")
        p.add_argument("--seed-asns-file", default=None,
                       help="file with known / suggested ASNs, one per line "
                            "(default <out>/suggested-asns.txt when it exists)")

    def common_build(p):
        p.add_argument("--max-expand", type=int, default=262144,
                       help="write the flat IPv4 list only when the collapsed total is at most "
                            "this many addresses (default 262144)")
        p.add_argument("--max-hosts", type=int, default=65536,
                       help="skip IPv4 prefixes wider than this many addresses (default 65536)")
        p.add_argument("--cidrs-name", default="cidrs.txt",
                       help="name of the IPv4 CIDR handoff file (default cidrs.txt)")
        # Accepted for old command lines; both behaviours are always on now.
        p.add_argument("--expand-ips", action="store_true", help=argparse.SUPPRESS)
        p.add_argument("--radb-fallback", action="store_true", help=argparse.SUPPRESS)

    a = sub.add_parser("auto", help="the full run: discover + corroborate + ownership rule + build")
    common(a)
    common_discover(a)
    common_build(a)

    d = sub.add_parser("discover", help="stages 5-7 only: candidates, corroboration, ownership rule")
    common(d)
    common_discover(d)

    b = sub.add_parser("build", help="stages 8-10 only: prefixes, RADB fallback, IPv4 expansion")
    common(b)
    b.add_argument("--asns", default="",
                   help="comma/space list, e.g. AS64500,AS64501 "
                        "(default: the OWNED ASNs in the candidates file)")
    b.add_argument("--justify", action="append", metavar="ASN=REASON",
                   help="one-line ownership justification per ASN (repeatable)")
    b.add_argument("--candidates", help="candidates JSON to carry source/verdict from "
                                        "(default <out>/<slug>-asn-candidates.json)")
    common_build(b)

    args = ap.parse_args()
    sl = slug(args.name)
    if not args.out:
        # Package layout: recon/<project>/asn (an explicit --out always wins).
        args.out = os.path.join("recon", args.project or sl, "asn")
    if not args.project_dir:
        args.project_dir = os.path.dirname(os.path.normpath(args.out)) or "."
    os.makedirs(args.out, exist_ok=True)
    ledger = Ledger(args.project_dir, args.name)

    try:
        if args.cmd in ("discover", "auto"):
            names = [args.name] + [x for x in args.alias if x.strip()]
            cands, owned = stage_discover(args, sl, names, ledger)
            if args.cmd == "auto":
                stage_build(args, sl, [c["asn_number"] for c in owned],
                            {c["asn_number"]: c for c in cands}, {},
                            "rule-confirmed (authoritative holder name equals target or alias)",
                            ledger)
        else:
            cpath = args.candidates or os.path.join(args.out, sl + "-asn-candidates.json")
            sources = load_candidates(cpath)
            asns = parse_asn_list(args.asns)
            attribution = "caller-supplied ASN list"
            if not asns:
                if not sources:
                    sys.exit("build: no --asns given and no candidates file at {}; "
                             "run `auto` first".format(cpath))
                asns = sorted(n for n, c in sources.items() if c.get("verdict") == "OWNED")
                attribution = "rule-confirmed (authoritative holder name equals target or alias)"
            stage_build(args, sl, asns, sources, parse_justify(args.justify), attribution, ledger)
    except Exception as e:
        ledger.add({"discover": STEP_DISCOVER, "auto": STEP_DISCOVER, "build": STEP_BUILD}[args.cmd],
                   "asn_recon.py " + args.cmd, "failed",
                   "unhandled {}: {}".format(type(e).__name__, e))
        raise
    finally:
        ledger.flush()


if __name__ == "__main__":
    main()
