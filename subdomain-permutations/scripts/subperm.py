#!/usr/bin/env python3
"""
subperm.py - subdomain permutation generator + resolver.

Reads a list of KNOWN subdomains, learns the naming conventions in use
(numeric ordinals, environment words, regions, token vocabulary, separator
style), generates permutation candidates that follow those same conventions,
then resolves the candidates over DNS to find the ones that actually exist.

Stdlib only. Resolution uses ProjectDiscovery `dnsx` as the primary resolver and
falls back to a built-in async UDP DNS client when dnsx is missing or fails; the
resolver used and the fallback reason are written to summary.json. `--http` probes
resolved hosts with ProjectDiscovery `httpx`. Set DNSX_BIN / HTTPX_BIN to point at
specific binaries (useful when the Python `httpx` CLI shadows ProjectDiscovery's
httpx on PATH). `--candidates FILE` merges candidates from external generators
(alterx, dnsgen) into the same resolution pass.
"""

import argparse
import asyncio
import ipaddress
import json
import os
import random
import re
import shutil
import string
import struct
import subprocess
import sys
import time
from collections import Counter, defaultdict

# ---------------------------------------------------------------------------
# Word groups: members of the same group are interchangeable in a hostname.
# Seeing one member is strong evidence the siblings exist too.
# ---------------------------------------------------------------------------

WORD_GROUPS = [
    # environments
    ["dev", "development", "devel", "dv"],
    ["test", "testing", "tst", "tests"],
    ["qa", "qc", "quality"],
    ["uat", "usertest", "acc", "acceptance", "accp"],
    ["stage", "staging", "stg", "stag", "stge"],
    ["preprod", "pre-prod", "preproduction", "pprd", "pre"],
    ["prod", "production", "prd", "live"],
    ["sandbox", "sbx", "sand", "sb"],
    ["demo", "poc", "pilot", "trial"],
    ["int", "integration", "intg", "internal"],
    ["perf", "load", "stress", "bench", "benchmark"],
    ["dr", "failover", "backup", "standby", "bcp"],
    ["canary", "blue", "green", "beta", "alpha", "rc", "next", "edge", "preview", "ppe"],
    ["sit", "e2e", "nft", "cert", "certification", "val", "validation"],
    ["lab", "labs", "experiment", "exp", "poc"],
    ["mgmt", "management", "admin", "ops", "console", "portal", "dashboard"],
    ["old", "new", "legacy", "v1", "v2", "v3", "next"],
    # tiers / roles
    ["api", "gateway", "gw", "svc", "service", "srv", "rest", "graphql", "grpc"],
    ["www", "web", "app", "site", "front", "frontend", "fe", "ui"],
    ["back", "backend", "be", "core", "engine", "worker"],
    ["db", "database", "sql", "mysql", "postgres", "pg", "mssql", "oracle", "mongo", "redis", "cache"],
    ["mail", "smtp", "imap", "pop", "mx", "exchange", "owa", "autodiscover"],
    ["vpn", "remote", "rdp", "citrix", "gateway", "access", "connect"],
    ["git", "gitlab", "github", "bitbucket", "svn", "code", "scm", "repo"],
    ["ci", "cd", "jenkins", "build", "pipeline", "drone", "runner", "teamcity", "bamboo"],
    ["log", "logs", "logging", "elk", "kibana", "splunk", "graylog", "syslog"],
    ["monitor", "monitoring", "grafana", "prometheus", "metrics", "status", "health", "nagios", "zabbix"],
    ["auth", "sso", "login", "idp", "oauth", "identity", "accounts", "iam", "keycloak", "okta", "adfs"],
    ["cdn", "static", "assets", "media", "img", "images", "files", "content", "download", "dl"],
    ["s3", "storage", "store", "bucket", "blob", "objects"],
    ["docs", "doc", "documentation", "wiki", "confluence", "kb", "help", "support", "faq"],
    ["jira", "ticket", "tickets", "servicedesk", "helpdesk", "itsm"],
    ["k8s", "kube", "kubernetes", "rancher", "openshift", "docker", "registry", "harbor", "nexus", "artifactory"],
    ["ns", "dns", "ns1", "ns2", "resolver"],
    ["ftp", "sftp", "files", "transfer", "share", "drive"],
    ["shop", "store", "cart", "checkout", "pay", "payment", "payments", "billing", "invoice"],
    ["crm", "erp", "sap", "salesforce", "hr", "intranet", "corp", "employee"],
    ["mobile", "m", "wap", "ios", "android", "tablet"],
    ["partner", "partners", "vendor", "supplier", "b2b", "client", "clients", "customer", "customers"],
    ["ads", "analytics", "track", "tracking", "pixel", "tag", "tags", "gtm"],
    ["ws", "socket", "websocket", "stream", "streaming", "rtmp", "live"],
    ["proxy", "lb", "edge", "waf", "ingress", "router", "balancer"],
    ["node", "host", "server", "vm", "box", "instance", "pod", "cluster", "shard", "replica"],
]

# Meta-group: every environment word is interchangeable with every other one,
# regardless of which fine-grained group it came from (stage-api -> dev-api, qa-api...).
ENV_META = [
    "dev", "development", "devel", "test", "testing", "tst", "qa", "uat", "acc",
    "stage", "staging", "stg", "preprod", "pre", "prod", "production", "prd",
    "sandbox", "sbx", "demo", "int", "internal", "perf", "load", "dr", "canary",
    "beta", "alpha", "rc", "preview", "sit", "e2e", "cert", "lab", "poc", "live",
]
WORD_GROUPS.append(ENV_META)

# region / locality tokens - swapping one for another is a classic win
REGION_GROUPS = [
    ["us", "eu", "ap", "apac", "emea", "latam", "amer", "na", "sa", "ca", "uk", "de", "fr", "jp", "au", "in", "br", "sg", "cn", "kr", "nl", "ie", "it", "es", "mx"],
    ["east", "west", "north", "south", "central", "ne", "nw", "se", "sw"],
    ["us-east-1", "us-east-2", "us-west-1", "us-west-2", "eu-west-1", "eu-west-2", "eu-west-3",
     "eu-central-1", "eu-north-1", "ap-south-1", "ap-southeast-1", "ap-southeast-2",
     "ap-northeast-1", "ap-northeast-2", "sa-east-1", "ca-central-1", "me-south-1", "af-south-1"],
    ["useast", "uswest", "euwest", "eucentral", "apsouth", "apsoutheast", "apnortheast"],
    ["iad", "dfw", "ord", "sjc", "lax", "sea", "ewr", "atl", "lhr", "fra", "ams", "cdg", "dub",
     "nrt", "hkg", "sin", "syd", "yyz", "gru", "bom", "arn", "waw", "mad", "mil", "zrh"],
    ["dc", "dc1", "dc2", "dc3", "colo", "site1", "site2", "primary", "secondary"],
]

# static high-value labels always worth trying as prefixes/new labels
COMMON_LABELS = [
    "dev", "test", "qa", "uat", "stage", "staging", "prod", "preprod", "sandbox", "demo",
    "internal", "intranet", "corp", "admin", "portal", "api", "api-dev", "api-test",
    "vpn", "mail", "remote", "git", "jenkins", "jira", "confluence", "grafana", "kibana",
    "status", "monitor", "metrics", "logs", "auth", "sso", "login", "id", "accounts",
    "cdn", "static", "assets", "media", "files", "download", "backup", "old", "new",
    "beta", "alpha", "canary", "preview", "next", "v1", "v2", "v3", "legacy",
    "mobile", "m", "app", "apps", "web", "www2", "ws", "gateway", "proxy", "lb",
    "db", "sql", "redis", "mongo", "elastic", "search", "queue", "mq", "kafka",
    "registry", "docker", "k8s", "rancher", "nexus", "artifactory", "s3", "storage",
]

NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

MULTI_TLDS = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "net.uk", "sch.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au", "id.au",
    "co.nz", "net.nz", "org.nz", "govt.nz",
    "co.jp", "or.jp", "ne.jp", "ac.jp", "go.jp",
    "com.br", "net.br", "org.br", "gov.br",
    "com.cn", "net.cn", "org.cn", "gov.cn", "edu.cn",
    "co.in", "net.in", "org.in", "gov.in", "ac.in",
    "co.za", "org.za", "net.za", "gov.za",
    "com.mx", "com.ar", "com.tr", "com.sg", "com.hk", "com.tw", "com.my",
    "co.kr", "or.kr", "co.il", "co.th", "com.ua", "com.pl", "com.ru",
    "co.id", "com.vn", "com.ph", "com.pk", "com.eg", "com.sa", "com.co",
    "eu.org", "uk.com", "us.com", "cloudfront.net", "amazonaws.com",
    "azurewebsites.net", "herokuapp.com", "github.io", "netlify.app", "vercel.app",
}

DANGLING_HINTS = [
    ("amazonaws.com", "AWS (S3/ELB/EB) - check for unclaimed bucket/instance"),
    ("cloudfront.net", "CloudFront distribution"),
    ("azurewebsites.net", "Azure App Service"),
    ("cloudapp.azure.com", "Azure cloud service"),
    ("trafficmanager.net", "Azure Traffic Manager"),
    ("blob.core.windows.net", "Azure Blob Storage"),
    ("herokuapp.com", "Heroku app"),
    ("herokudns.com", "Heroku DNS"),
    ("github.io", "GitHub Pages"),
    ("gitlab.io", "GitLab Pages"),
    ("netlify.app", "Netlify"),
    ("vercel.app", "Vercel"),
    ("pantheonsite.io", "Pantheon"),
    ("wpengine.com", "WP Engine"),
    ("shopify.com", "Shopify"),
    ("myshopify.com", "Shopify store"),
    ("zendesk.com", "Zendesk"),
    ("desk.com", "Desk.com"),
    ("statuspage.io", "Statuspage"),
    ("uservoice.com", "UserVoice"),
    ("readthedocs.io", "ReadTheDocs"),
    ("surge.sh", "Surge"),
    ("bitbucket.io", "Bitbucket"),
    ("fastly.net", "Fastly"),
    ("ghost.io", "Ghost"),
    ("helpscoutdocs.com", "HelpScout"),
    ("agilecrm.com", "AgileCRM"),
    ("tictail.com", "Tictail"),
    ("launchrock.com", "LaunchRock"),
    ("unbouncepages.com", "Unbounce"),
]

# ---------------------------------------------------------------------------
# Parsing / tokenizing
# ---------------------------------------------------------------------------

HOST_RE = re.compile(r"[a-z0-9_\-\.\*]+", re.I)
TOKEN_SPLIT = re.compile(r"[-_]+")
NUM_SPLIT = re.compile(r"^(.*?)(\d+)$")


def clean_host(line):
    """Strip scheme, path, port, wildcard, trailing dot. Return lowercase host or None."""
    s = line.strip().lstrip("\ufeff").lower()
    if not s or s.startswith("#"):
        return None
    s = re.sub(r"^[a-z]+://", "", s)
    s = s.split("/")[0].split("?")[0]
    s = s.split("@")[-1]
    s = s.split(":")[0]
    s = s.strip(".")
    if s.startswith("*."):
        s = s[2:]
    if not s or "." not in s:
        return None
    if not re.fullmatch(r"[a-z0-9\-\._]+", s):
        return None
    try:
        ipaddress.ip_address(s)
        return None
    except ValueError:
        pass
    return s


def guess_root(hosts, override=None):
    """Determine the registrable domain shared by the corpus."""
    if override:
        return override.strip().lower().strip(".")
    counts = Counter()
    for h in hosts:
        parts = h.split(".")
        if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_TLDS:
            counts[".".join(parts[-3:])] += 1
        elif len(parts) >= 2:
            counts[".".join(parts[-2:])] += 1
    if not counts:
        return None
    return counts.most_common(1)[0][0]


def sub_part(host, root):
    """The part left of the root domain ('' for the apex)."""
    if host == root:
        return ""
    if host.endswith("." + root):
        return host[: -(len(root) + 1)]
    return None


def tokens_of(label):
    """Split a DNS label into tokens, separating trailing digits."""
    out = []
    for piece in TOKEN_SPLIT.split(label):
        if not piece:
            continue
        # split letter/digit boundaries: "web01api" -> web,01,api
        for chunk in re.findall(r"[a-z]+|\d+", piece):
            out.append(chunk)
    return out


def num_variants(n, width):
    """Numeric neighbours for n, honouring zero padding width."""
    vals = set()
    for cand in range(max(0, n - 2), n + 6):
        vals.add(cand)
    for cand in (0, 1, 2, 3, 10, n * 2, n + 10):
        if 0 <= cand <= 999:
            vals.add(cand)
    vals.discard(n)
    out = []
    for v in sorted(vals):
        out.append(str(v).zfill(width) if width > 1 else str(v))
        if width > 1 and len(str(v)) < width:
            out.append(str(v))
    return out


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

class Corpus:
    def __init__(self, hosts, root):
        self.root = root
        self.hosts = []           # full hostnames in scope
        self.subs = []            # sub part, e.g. "o1.stage-api"
        self.depth_labels = defaultdict(Counter)   # depth index -> label counter
        self.token_freq = Counter()
        self.token_by_depth = defaultdict(Counter)
        self.numeric = []         # (host, label, base, num, width)
        self.separators = Counter()
        self.out_of_scope = []

        for h in hosts:
            sp = sub_part(h, root)
            if sp is None:
                self.out_of_scope.append(h)
                continue
            self.hosts.append(h)
            if sp == "":
                continue
            self.subs.append(sp)
            labels = sp.split(".")
            # depth 0 is the label immediately left of the root
            for i, lab in enumerate(reversed(labels)):
                self.depth_labels[i][lab] += 1
                for t in tokens_of(lab):
                    self.token_freq[t] += 1
                    self.token_by_depth[i][t] += 1
                if "-" in lab:
                    self.separators["-"] += 1
                if "_" in lab:
                    self.separators["_"] += 1
                m = NUM_SPLIT.match(lab)
                if m and m.group(1):
                    self.numeric.append((h, lab, m.group(1), int(m.group(2)), len(m.group(2))))
                else:
                    for piece in TOKEN_SPLIT.split(lab):
                        mm = NUM_SPLIT.match(piece)
                        if mm and mm.group(1):
                            self.numeric.append((h, lab, mm.group(1), int(mm.group(2)), len(mm.group(2))))
            if len(labels) > 1:
                self.separators["."] += 1

    def known_set(self):
        return set(self.hosts)

    def summary(self):
        groups_hit = []
        vocab = set(self.token_freq)
        for grp in WORD_GROUPS + REGION_GROUPS:
            seen = [w for w in grp if w in vocab]
            if seen:
                missing = [w for w in grp if w not in vocab]
                groups_hit.append({"seen": seen, "missing": missing[:12]})
        numeric_bases = Counter()
        for _, _, base, num, width in self.numeric:
            numeric_bases[(base, width)] += 1
        return {
            "root": self.root,
            "in_scope_hosts": len(self.hosts),
            "out_of_scope_hosts": len(self.out_of_scope),
            "max_depth": (max(self.depth_labels) + 1) if self.depth_labels else 0,
            "top_tokens": self.token_freq.most_common(40),
            "top_labels_depth0": self.depth_labels[0].most_common(30) if self.depth_labels else [],
            "separator_usage": dict(self.separators),
            "numeric_series": [
                {"base": b, "width": w, "observed": sorted({n for _, _, bb, n, ww in self.numeric if bb == b and ww == w}), "count": c}
                for (b, w), c in numeric_bases.most_common(30)
            ],
            "word_groups_matched": groups_hit[:40],
        }


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------

class Generator:
    def __init__(self, corpus, extra_words=None, aggressive=False, max_candidates=50000):
        self.c = corpus
        self.known = corpus.known_set()
        self.extra_words = extra_words or []
        self.aggressive = aggressive
        self.max_candidates = max_candidates
        self.cands = {}   # host -> (priority, strategy)
        self.dropped = 0  # candidates cut by max_candidates

    def add(self, sub, strategy, priority):
        if not sub:
            return
        sub = sub.strip(".-_").lower()
        if not sub:
            return
        for lab in sub.split("."):
            if not lab or len(lab) > 63 or not re.fullmatch(r"[a-z0-9\-_]+", lab):
                return
            if lab.startswith("-") or lab.endswith("-"):
                return
        host = f"{sub}.{self.c.root}"
        if len(host) > 253 or host in self.known:
            return
        prev = self.cands.get(host)
        if prev is None or priority < prev[0]:
            self.cands[host] = (priority, strategy)

    # --- helpers ----------------------------------------------------------

    def _swap_label(self, sub, old_label, new_label):
        labels = sub.split(".")
        for i, lab in enumerate(labels):
            if lab == old_label:
                labels[i] = new_label
                return ".".join(labels)
        return None

    # --- strategies -------------------------------------------------------

    def numeric_series(self):
        """o1 -> o2, o3 ... web01 -> web02. Highest signal strategy."""
        for host, label, base, num, width in self.c.numeric:
            sp = sub_part(host, self.c.root)
            for nv in num_variants(num, width):
                new_label = label.replace(f"{base}{str(num).zfill(width)}", f"{base}{nv}", 1)
                if new_label == label:
                    new_label = re.sub(re.escape(base) + r"0*" + str(num) + r"\b", base + nv, label, count=1)
                if new_label != label:
                    self.add(self._swap_label(sp, label, new_label), "numeric-series", 1)
        # bare-word ordinals: "one" -> "two"
        for sp in set(self.c.subs):
            for lab in sp.split("."):
                toks = tokens_of(lab)
                for word, val in NUM_WORDS.items():
                    if word not in toks:
                        continue
                    for other, oval in NUM_WORDS.items():
                        if oval != val and abs(oval - val) <= 4:
                            self.add(self._swap_label(sp, lab, lab.replace(word, other)), "numeric-word", 3)
        # add a number to labels that have none
        if self.aggressive:
            for lab, _ in self.c.depth_labels[0].most_common(60):
                if not re.search(r"\d", lab):
                    for n in ("1", "2", "3", "01", "02"):
                        self.add(f"{lab}{n}", "numeric-append", 4)
                        self.add(f"{lab}-{n}", "numeric-append", 5)

    def word_group_swap(self):
        """stage-api -> prod-api, uat-api, qa-api ..."""
        for sp in set(self.c.subs):
            labels = sp.split(".")
            for li, lab in enumerate(labels):
                pieces = re.split(r"([-_])", lab)
                for pi, piece in enumerate(pieces):
                    if piece in ("-", "_") or not piece:
                        continue
                    base, numsfx = piece, ""
                    m = NUM_SPLIT.match(piece)
                    if m and m.group(1):
                        base, numsfx = m.group(1), m.group(2)
                    for grp, prio, name in ((WORD_GROUPS, 1, "env-swap"), (REGION_GROUPS, 2, "region-swap")):
                        for g in grp:
                            if base in g:
                                for sib in g:
                                    if sib == base:
                                        continue
                                    np = list(pieces)
                                    np[pi] = sib + numsfx
                                    nl = list(labels)
                                    nl[li] = "".join(np)
                                    self.add(".".join(nl), name, prio)

    def token_recombination(self):
        """Swap a token for another token seen at the same depth elsewhere."""
        limit = 40 if not self.aggressive else 120
        for depth, counter in self.c.token_by_depth.items():
            vocab = [t for t, _ in counter.most_common(limit)]
            for sp in set(self.c.subs):
                labels = sp.split(".")
                if depth >= len(labels):
                    continue
                li = len(labels) - 1 - depth
                lab = labels[li]
                pieces = re.split(r"([-_])", lab)
                for pi, piece in enumerate(pieces):
                    if piece in ("-", "_") or not piece:
                        continue
                    for t in vocab:
                        if t == piece or not t.isalpha():
                            continue
                        np = list(pieces)
                        np[pi] = t
                        nl = list(labels)
                        nl[li] = "".join(np)
                        self.add(".".join(nl), "token-recombination", 6)

    def affix(self):
        """Apply observed and common words as prefix/suffix/new label on every known sub."""
        words = [t for t, c in self.c.token_freq.most_common(50) if t.isalpha() and len(t) > 1]
        words += [w for w in COMMON_LABELS if w not in words]
        words += [w for w in self.extra_words if w not in words]
        sep = "-" if self.c.separators.get("-", 0) >= self.c.separators.get("_", 0) else "_"
        subs = list(set(self.c.subs))
        if not self.aggressive:
            subs = subs[:400]
            words = words[:80]
        for sp in subs:
            head = sp.split(".")[0]
            for w in words:
                if w in tokens_of(head):
                    continue
                self.add(f"{w}{sep}{sp}", "affix-prefix", 7)
                self.add(f"{head}{sep}{w}" + ("." + ".".join(sp.split(".")[1:]) if "." in sp else ""), "affix-suffix", 8)
                self.add(f"{w}.{sp}", "affix-newlabel", 9)

    def separator_variants(self):
        """dev-api <-> dev.api <-> devapi <-> api-dev"""
        for sp in set(self.c.subs):
            labels = sp.split(".")
            for li, lab in enumerate(labels):
                parts = [p for p in TOKEN_SPLIT.split(lab) if p]
                if len(parts) < 2:
                    continue
                joins = ["-".join(parts), "_".join(parts), "".join(parts), ".".join(parts)]
                if len(parts) <= 3:
                    joins += ["-".join(reversed(parts)), "".join(reversed(parts)), ".".join(reversed(parts))]
                for j in joins:
                    nl = list(labels)
                    nl[li] = j
                    cand = ".".join(nl)
                    if cand != sp:
                        self.add(cand, "separator-variant", 4)
            # flatten / expand depth: a.b.root <-> a-b.root
            if len(labels) > 1:
                self.add("-".join(labels), "depth-flatten", 5)
                self.add(".".join(labels[::-1]), "depth-reverse", 9)

    def standalone_words(self):
        """Plain single-label guesses from vocabulary + common list."""
        pool = [w for w in COMMON_LABELS] + self.extra_words
        pool += [t for t, c in self.c.token_freq.most_common(60) if t.isalpha()]
        for w in pool:
            self.add(w, "standalone-word", 6)
        # apply each word group's missing siblings as standalone labels
        vocab = set(self.c.token_freq)
        for grp in WORD_GROUPS:
            if any(w in vocab for w in grp):
                for w in grp:
                    self.add(w, "group-standalone", 5)

    def run(self):
        self.numeric_series()
        self.word_group_swap()
        self.separator_variants()
        self.standalone_words()
        self.affix()
        self.token_recombination()
        ordered = sorted(self.cands.items(), key=lambda kv: (kv[1][0], len(kv[0]), kv[0]))
        if len(ordered) > self.max_candidates:
            self.dropped = len(ordered) - self.max_candidates
            ordered = ordered[: self.max_candidates]
        return ordered


# ---------------------------------------------------------------------------
# DNS
# ---------------------------------------------------------------------------

DEFAULT_RESOLVERS = ["1.1.1.1", "8.8.8.8", "9.9.9.9", "1.0.0.1", "8.8.4.4", "208.67.222.222"]


def encode_name(name):
    out = b""
    for lab in name.rstrip(".").split("."):
        b = lab.encode("idna") if any(ord(c) > 127 for c in lab) else lab.encode()
        out += bytes([len(b)]) + b
    return out + b"\x00"


def read_name(data, off):
    labels = []
    jumped = False
    orig = off
    hops = 0
    while True:
        if off >= len(data):
            raise ValueError("truncated name")
        ln = data[off]
        if ln == 0:
            off += 1
            break
        if ln & 0xC0 == 0xC0:
            ptr = struct.unpack("!H", data[off:off + 2])[0] & 0x3FFF
            if not jumped:
                orig = off + 2
            jumped = True
            off = ptr
            hops += 1
            if hops > 20:
                raise ValueError("pointer loop")
            continue
        off += 1
        labels.append(data[off:off + ln].decode("utf-8", "replace"))
        off += ln
    return ".".join(labels), (orig if jumped else off)


def parse_response(data):
    if len(data) < 12:
        raise ValueError("short")
    qid, flags, qd, an, ns, ar = struct.unpack("!HHHHHH", data[:12])
    rcode = flags & 0xF
    off = 12
    for _ in range(qd):
        _, off = read_name(data, off)
        off += 4
    answers = []
    for _ in range(an):
        name, off = read_name(data, off)
        rtype, rclass, ttl, rdlen = struct.unpack("!HHIH", data[off:off + 10])
        off += 10
        rdata = data[off:off + rdlen]
        if rtype == 1 and rdlen == 4:
            answers.append(("A", ".".join(str(b) for b in rdata)))
        elif rtype == 28 and rdlen == 16:
            answers.append(("AAAA", str(ipaddress.IPv6Address(rdata))))
        elif rtype == 5:
            cn, _ = read_name(data, off)
            answers.append(("CNAME", cn.lower()))
        off += rdlen
    return qid, rcode, answers


class DNSProto(asyncio.DatagramProtocol):
    def __init__(self):
        self.pending = {}
        self.transport = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        try:
            qid, rcode, answers = parse_response(data)
        except Exception:
            return
        fut = self.pending.pop(qid, None)
        if fut and not fut.done():
            fut.set_result((rcode, answers))

    def error_received(self, exc):
        pass


class DNSClient:
    def __init__(self, resolvers, concurrency=150, timeout=3.0, retries=2):
        self.resolvers = resolvers
        self.concurrency = concurrency
        self.timeout = timeout
        self.retries = retries
        self.protos = []
        self.sem = None

    async def start(self):
        loop = asyncio.get_running_loop()
        for r in self.resolvers:
            try:
                _, proto = await loop.create_datagram_endpoint(DNSProto, remote_addr=(r, 53))
                self.protos.append(proto)
            except Exception as e:
                print(f"[!] resolver {r} unusable: {e}", file=sys.stderr)
        if not self.protos:
            raise RuntimeError("no usable resolvers")
        self.sem = asyncio.Semaphore(self.concurrency)

    def close(self):
        for p in self.protos:
            try:
                p.transport.close()
            except Exception:
                pass

    async def query(self, name, qtype=1):
        async with self.sem:
            for attempt in range(self.retries + 1):
                proto = self.protos[random.randrange(len(self.protos))]
                qid = random.randrange(1, 65535)
                tries = 0
                while qid in proto.pending and tries < 50:
                    qid = random.randrange(1, 65535)
                    tries += 1
                pkt = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0)
                pkt += encode_name(name) + struct.pack("!HH", qtype, 1)
                fut = asyncio.get_running_loop().create_future()
                proto.pending[qid] = fut
                try:
                    proto.transport.sendto(pkt)
                    rcode, answers = await asyncio.wait_for(fut, self.timeout)
                    return rcode, answers
                except asyncio.TimeoutError:
                    proto.pending.pop(qid, None)
                    continue
                except Exception:
                    proto.pending.pop(qid, None)
                    continue
            return None, []


def rand_label(n=12):
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(n))


async def detect_wildcards(client, zones, probes=3):
    """Return {zone: set_of_wildcard_answers}. Empty set means no wildcard."""
    wc = {}
    for zone in zones:
        answers = set()
        hits = 0
        for _ in range(probes):
            rcode, ans = await client.query(f"{rand_label()}.{zone}")
            if ans:
                hits += 1
                for t, v in ans:
                    answers.add(v)
        wc[zone] = answers if hits >= 2 else set()
    return wc


async def resolve_all(client, hosts, wildcards, progress_every=500):
    results = []
    done = [0]
    total = len(hosts)

    async def one(h):
        rcode, ans = await client.query(h)
        done[0] += 1
        if progress_every and done[0] % progress_every == 0:
            print(f"[.] resolved {done[0]}/{total}", file=sys.stderr)
        if not ans:
            return None
        vals = {v for _, v in ans}
        zone = h.split(".", 1)[1]
        wc = wildcards.get(zone, set())
        if wc and vals and vals.issubset(wc):
            return None
        cname = next((v for t, v in ans if t == "CNAME"), None)
        ips = sorted({v for t, v in ans if t in ("A", "AAAA")})
        return {"host": h, "ips": ips, "cname": cname, "wildcard_zone": bool(wc)}

    tasks = [asyncio.ensure_future(one(h)) for h in hosts]
    for fut in asyncio.as_completed(tasks):
        r = await fut
        if r:
            results.append(r)
    results.sort(key=lambda r: r["host"])
    return results


def find_pd_tool(name, env_var):
    """Locate a ProjectDiscovery binary. An env var (DNSX_BIN / HTTPX_BIN) wins over PATH.
    Rejects same-named tools that are not ProjectDiscovery's (e.g. the Python `httpx` CLI)."""
    path = os.environ.get(env_var) or shutil.which(name)
    if not path:
        return None
    try:
        p = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=20)
        banner = (p.stdout or "") + (p.stderr or "")
    except Exception:
        return None
    if "projectdiscovery" in banner.lower() or "current version" in banner.lower():
        return path
    print(f"[!] '{path}' does not look like ProjectDiscovery {name}; ignoring it "
          f"(set {env_var} to the right binary)", file=sys.stderr)
    return None


def resolve_with_dnsx(hosts, out_dir, rate, root=None, resolvers=None):
    """Primary resolver. Returns (results, None) on success or (None, reason) when dnsx
    is missing or failed, so the caller can fall back to the built-in resolver."""
    dnsx = find_pd_tool("dnsx", "DNSX_BIN")
    if not dnsx:
        return None, "ProjectDiscovery dnsx not found (PATH / DNSX_BIN)"
    inp = os.path.join(out_dir, ".dnsx-in.txt")
    outp = os.path.join(out_dir, ".dnsx-out.json")
    with open(inp, "w", encoding="utf-8") as f:
        f.write("\n".join(hosts) + "\n")
    cmd = [dnsx, "-l", inp, "-a", "-cname", "-resp", "-json", "-silent", "-rl", str(rate), "-o", outp]
    if root:
        cmd += ["-wd", root]          # dnsx wildcard filtering for the root zone
    if resolvers:
        cmd += ["-r", resolvers]      # file path or comma list, same as --resolvers
    def cleanup():
        for p_ in (inp, outp):
            try:
                os.remove(p_)
            except OSError:
                pass

    try:
        if os.path.exists(outp):
            os.remove(outp)           # never read a stale result file
        proc = subprocess.run(cmd, check=False, capture_output=True, timeout=3600)
    except Exception as e:
        cleanup()
        return None, f"dnsx could not be run: {e}"
    if proc.returncode != 0 and not os.path.exists(outp):
        err = (proc.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        cleanup()
        return None, f"dnsx exit code {proc.returncode}: {err[-1][:200] if err else 'no output'}"
    results = []
    if os.path.exists(outp):
        for line in open(outp, encoding="utf-8", errors="replace"):
            line = line.strip()
            if not line:
                continue
            try:
                j = json.loads(line)
            except Exception:
                continue
            results.append({
                "host": j.get("host"),
                "ips": j.get("a", []) or [],
                "cname": (j.get("cname") or [None])[0] if isinstance(j.get("cname"), list) else j.get("cname"),
                "wildcard_zone": False,
            })
    cleanup()
    return results, None


def probe_http(hosts, out_dir):
    """Returns (rows, status). rows is None unless status == "done"."""
    if not hosts:
        return None, "no-resolved-hosts"
    httpx = find_pd_tool("httpx", "HTTPX_BIN")
    if not httpx:
        print("[!] --http requested but ProjectDiscovery httpx was not found (PATH / HTTPX_BIN); "
              "HTTP probe not performed", file=sys.stderr)
        return None, "httpx-not-found"
    inp = os.path.join(out_dir, ".httpx-in.txt")
    with open(inp, "w", encoding="utf-8") as f:
        f.write("\n".join(hosts) + "\n")
    try:
        p = subprocess.run(
            [httpx, "-l", inp, "-silent", "-json", "-status-code", "-title", "-tech-detect",
             "-follow-redirects", "-timeout", "8", "-retries", "1"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    except Exception as e:
        return None, f"failed: {e}"
    finally:
        try:
            os.remove(inp)
        except OSError:
            pass
    out = []
    for line in p.stdout.splitlines():
        try:
            j = json.loads(line)
        except Exception:
            continue
        out.append({
            "url": j.get("url"), "status": j.get("status_code"),
            "title": j.get("title"), "tech": j.get("tech") or j.get("technologies"),
            "webserver": j.get("webserver"), "content_length": j.get("content_length"),
        })
    if p.returncode != 0 and not out:
        err = (p.stderr or "").strip().splitlines()
        return None, f"failed: httpx exit code {p.returncode}: {err[-1][:200] if err else 'no output'}"
    return out, "done"


def dangling_note(cname, root):
    if not cname:
        return None
    if cname.endswith("." + root) or cname == root:
        return None
    for suffix, note in DANGLING_HINTS:
        if cname.endswith(suffix):
            return note
    return "external CNAME"


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def write_report(out_dir, analysis, ordered, results, http, elapsed, known_count, resolved_only):
    strat = Counter(s for _, (_, s) in ordered)
    by_strategy = defaultdict(list)
    prio_of = {h: v for h, v in ordered}
    lines = []
    lines.append(f"# Subdomain permutation scan - {analysis['root']}\n")
    lines.append(f"- Known subdomains supplied: **{known_count}**")
    lines.append(f"- Candidates generated: **{len(ordered)}**")
    lines.append(f"- New hosts resolved: **{len(results)}**")
    lines.append(f"- Runtime: {elapsed:.1f}s\n")

    lines.append("## Naming patterns learned\n")
    if analysis["numeric_series"]:
        lines.append("**Numeric series**\n")
        lines.append("| base | width | observed values | hosts |")
        lines.append("|---|---|---|---|")
        for n in analysis["numeric_series"][:15]:
            lines.append(f"| `{n['base']}` | {n['width']} | {', '.join(str(v) for v in n['observed'][:20])} | {n['count']} |")
        lines.append("")
    if analysis["word_groups_matched"]:
        lines.append("**Word groups in use** (seen -> siblings tried)\n")
        for g in analysis["word_groups_matched"][:15]:
            lines.append(f"- seen `{'`, `'.join(g['seen'])}` -> tried `{'`, `'.join(g['missing'][:8])}`")
        lines.append("")
    lines.append("**Most common tokens**: " + ", ".join(f"`{t}`({c})" for t, c in analysis["top_tokens"][:25]) + "\n")
    lines.append(f"**Separator usage**: {analysis['separator_usage']}\n")

    lines.append("## Candidates by strategy\n")
    lines.append("| strategy | candidates | resolved |")
    lines.append("|---|---|---|")
    hitcount = Counter()
    for r in results:
        p = prio_of.get(r["host"])
        if p:
            hitcount[p[1]] += 1
    for s, c in strat.most_common():
        lines.append(f"| {s} | {c} | {hitcount.get(s, 0)} |")
    lines.append("")

    lines.append("## New hosts found\n")
    if not results:
        lines.append("_None resolved._\n")
    else:
        lines.append("| host | strategy | IPs | CNAME | note |")
        lines.append("|---|---|---|---|---|")
        for r in results:
            p = prio_of.get(r["host"])
            note = dangling_note(r.get("cname"), analysis["root"]) or ""
            lines.append(f"| `{r['host']}` | {p[1] if p else '-'} | {', '.join(r['ips'][:3]) or '-'} | "
                         f"{r.get('cname') or '-'} | {note} |")
        lines.append("")

    if http:
        lines.append("## HTTP probe\n")
        lines.append("| url | status | title | tech |")
        lines.append("|---|---|---|---|")
        for h in http:
            tech = ", ".join(h["tech"]) if isinstance(h.get("tech"), list) else (h.get("tech") or "")
            title = (h.get("title") or "").replace("|", "/")[:60]
            lines.append(f"| {h['url']} | {h.get('status')} | {title} | {tech} |")
        lines.append("")

    interesting = [r for r in results if dangling_note(r.get("cname"), analysis["root"])]
    if interesting:
        lines.append("## Worth a manual look\n")
        for r in interesting:
            lines.append(f"- `{r['host']}` -> `{r['cname']}` ({dangling_note(r['cname'], analysis['root'])})")
        lines.append("")

    lines.append("## Next steps\n")
    lines.append("- Feed `resolved.txt` back in as the known list and re-run: newly found hosts extend the pattern set.")
    lines.append("- Re-run with `--aggressive` to widen recombination and affixing.")
    lines.append("- Port-scan / HTTP-probe the new hosts; non-prod names often have weaker controls.\n")

    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Subdomain permutation generator and resolver")
    ap.add_argument("input", nargs="?", help="file of known subdomains (or - for stdin)")
    ap.add_argument("--domain", help="root domain to scope to (auto-detected otherwise)")
    ap.add_argument("--out", help="output directory (default recon/<project>/subs/<domain>)")
    ap.add_argument("--project", help="project slug for the default output path (default: the root domain)")
    ap.add_argument("--wordlist", help="extra words to use as prefixes/suffixes/labels")
    ap.add_argument("--max", type=int, default=50000, help="max candidates (default 50000)")
    ap.add_argument("--aggressive", action="store_true", help="wider recombination and affixing")
    ap.add_argument("--analyze-only", action="store_true", help="print pattern analysis, no generation")
    ap.add_argument("--no-resolve", action="store_true", help="generate candidates only")
    ap.add_argument("--resolvers", help="file or comma list of DNS resolvers")
    ap.add_argument("--concurrency", type=int, default=150)
    ap.add_argument("--timeout", type=float, default=3.0)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--rate", type=int, default=1000, help="dnsx rate limit (default 1000)")
    ap.add_argument("--http", action="store_true",
                    help="probe resolved hosts with ProjectDiscovery httpx (HTTPX_BIN or PATH)")
    ap.add_argument("--no-dnsx", action="store_true",
                    help="do not call dnsx; resolve with the built-in resolver only")
    ap.add_argument("--candidates", action="append", default=[], metavar="FILE",
                    help="file of extra candidate hosts from an external generator (alterx, dnsgen); "
                         "repeatable. In-scope, not-yet-known hosts are resolved with the rest and "
                         "tagged external-<file name> in the report")
    ap.add_argument("--max-external", type=int, default=500000,
                    help="max candidates taken from each --candidates file (default 500000)")
    ap.add_argument("--pipeline-names", action="store_true",
                    help="also write <root>-permutations-raw.txt, <root>-permutations.txt and "
                         "<root>-new-from-permutations.txt (subdomain-orchestrator contract)")
    args = ap.parse_args()

    def default_out(root_):
        """Package layout: recon/<project>/subs/<apex>; an explicit --out always wins."""
        if args.out:
            return args.out
        return os.path.join("recon", (args.project or root_).strip(), "subs", root_)

    def fail(msg):
        """Exit non-zero. In pipeline mode, first leave empty output files so a merge step still works."""
        print(f"[!] {msg}", file=sys.stderr)
        if args.pipeline_names and args.domain:
            root_ = args.domain.strip().lower().strip(".")
            od = default_out(root_)
            os.makedirs(od, exist_ok=True)
            for suffix in ("permutations-raw", "permutations", "new-from-permutations"):
                open(os.path.join(od, f"{root_}-{suffix}.txt"), "w", encoding="utf-8").close()
            print(f"[!] wrote empty {root_}-permutations*.txt files in {os.path.abspath(od)}",
                  file=sys.stderr)
        sys.exit(1)

    # --- read input
    if args.input in (None, "-"):
        # decode bytes ourselves: Windows PowerShell pipes may prepend a UTF-8 BOM
        raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace").splitlines()
    else:
        try:
            with open(args.input, encoding="utf-8-sig", errors="replace") as fh:
                raw = fh.read().splitlines()
        except OSError as e:
            fail(f"cannot read input file: {e}")
    hosts = []
    seen = set()
    for line in raw:
        h = clean_host(line)
        if h and h not in seen:
            seen.add(h)
            hosts.append(h)
    if not hosts:
        fail("no valid hostnames in input")

    root = guess_root(hosts, args.domain)
    if not root:
        fail("could not determine root domain; pass --domain")

    corpus = Corpus(hosts, root)
    if not corpus.hosts:
        fail(f"no hosts under {root}")
    analysis = corpus.summary()

    out_dir = default_out(root)
    os.makedirs(out_dir, exist_ok=True)
    # normalised in-scope input: clean ASCII list for alterx / dnsgen and for the next round
    with open(os.path.join(out_dir, "known-clean.txt"), "w", encoding="utf-8", newline="\n") as fh:
        for h in corpus.hosts:
            fh.write(h + "\n")
    with open(os.path.join(out_dir, "analysis.json"), "w", encoding="utf-8") as f:
        json.dump(analysis, f, indent=2)

    if args.analyze_only:
        print(json.dumps(analysis, indent=2))
        return

    extra = []
    if args.wordlist:
        with open(args.wordlist, encoding="utf-8-sig", errors="replace") as fh:
            extra = [w.strip().lower() for w in fh if w.strip()
                     and re.fullmatch(r"[a-z0-9\-_]+", w.strip().lower())]

    t0 = time.time()
    print(f"[*] root domain: {root}  |  known in-scope hosts: {len(corpus.hosts)}"
          f"  |  out of scope skipped: {len(corpus.out_of_scope)}", file=sys.stderr)
    gen = Generator(corpus, extra_words=extra, aggressive=args.aggressive, max_candidates=args.max)
    ordered = gen.run()
    builtin_count = len(ordered)
    print(f"[*] generated {builtin_count} candidates"
          + (f" ({gen.dropped} more cut by --max {args.max})" if gen.dropped else ""), file=sys.stderr)

    # --- external generator candidates (alterx, dnsgen ...)
    external = {}
    known_hosts = corpus.known_set()
    have = {h for h, _ in ordered}
    for path in args.candidates:
        label = "external-" + os.path.splitext(os.path.basename(path))[0]
        info = {"file": path, "lines": 0, "added": 0, "dropped_by_max_external": 0, "error": None}
        external[label] = info
        try:
            fh = open(path, encoding="utf-8-sig", errors="replace")
        except OSError as e:
            info["error"] = str(e)
            print(f"[!] cannot read candidates file {path}: {e}", file=sys.stderr)
            continue
        with fh:
            for line in fh:
                info["lines"] += 1
                h = clean_host(line.replace("\x00", ""))
                if not h or h in have or h in known_hosts or len(h) > 253:
                    continue
                sp = sub_part(h, root)
                if not sp or any(not lab or len(lab) > 63 or lab.startswith("-") or lab.endswith("-")
                                 for lab in sp.split(".")):
                    continue
                if info["added"] >= args.max_external:
                    info["dropped_by_max_external"] += 1
                    continue
                have.add(h)
                ordered.append((h, (10, label)))
                info["added"] += 1
        print(f"[*] {label}: {info['added']} new candidates from {info['lines']} lines"
              + (f" ({info['dropped_by_max_external']} cut by --max-external)"
                 if info["dropped_by_max_external"] else ""), file=sys.stderr)

    def write_lines(name, items):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as fh:
            for item in items:
                fh.write(item + "\n")

    cand_hosts = [h for h, _ in ordered]
    write_lines("candidates.txt", cand_hosts)

    results = []
    http = None
    resolver_used = "none (--no-resolve)"
    fallback_reason = None
    http_status = "not-requested"
    if not args.no_resolve:
        results = None
        if args.no_dnsx:
            fallback_reason = "--no-dnsx given"
        else:
            results, fallback_reason = resolve_with_dnsx(cand_hosts, out_dir, args.rate, root=root,
                                                         resolvers=args.resolvers)
            if results is not None:
                resolver_used = "dnsx"
                print(f"[*] resolved via dnsx: {len(results)} hits", file=sys.stderr)
        if results is None:
            resolver_used = "builtin"
            print(f"[!] dnsx not used ({fallback_reason}); falling back to the built-in resolver",
                  file=sys.stderr)
            resolvers = DEFAULT_RESOLVERS
            if args.resolvers:
                if os.path.exists(args.resolvers):
                    with open(args.resolvers, encoding="utf-8-sig", errors="replace") as fh:
                        resolvers = [l.strip() for l in fh if l.strip() and not l.startswith("#")]
                else:
                    resolvers = [r.strip() for r in args.resolvers.split(",") if r.strip()]
            results = asyncio.run(_run_dns(cand_hosts, corpus, resolvers, args))
        # never report a host that was already known
        known = corpus.known_set()
        results = [r for r in results if r.get("host") and r["host"] not in known]
        write_lines("resolved.txt", [r["host"] for r in results])
        with open(os.path.join(out_dir, "resolved.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        print(f"[*] {len(results)} new hosts resolved", file=sys.stderr)

        if args.http:
            http, http_status = probe_http([r["host"] for r in results], out_dir)
            if http is not None:
                with open(os.path.join(out_dir, "http.json"), "w", encoding="utf-8") as f:
                    json.dump(http, f, indent=2)

    pipeline_files = {}
    if args.pipeline_names:
        pipeline_files["raw"] = f"{root}-permutations-raw.txt"
        write_lines(pipeline_files["raw"], cand_hosts)
        if not args.no_resolve:
            # resolved.txt already excludes known hosts, so both files carry the same list
            pipeline_files["resolved"] = f"{root}-permutations.txt"
            pipeline_files["new"] = f"{root}-new-from-permutations.txt"
            write_lines(pipeline_files["resolved"], [r["host"] for r in results])
            write_lines(pipeline_files["new"], [r["host"] for r in results])

    elapsed = time.time() - t0
    strategy_of = dict(ordered)
    write_report(out_dir, analysis, ordered, results, http, elapsed, len(corpus.hosts), None)
    summary = {
        "root": root,
        "known": len(corpus.hosts),
        "candidates": len(ordered),
        "resolved": len(results),
        "candidate_sources": dict({"builtin": builtin_count},
                                  **{k: v["added"] for k, v in external.items()}),
        "candidates_cut_by_max": gen.dropped,
        "external": external,
        "resolved_by_source": dict(Counter(
            ("builtin" if s_ < 10 else st_) for s_, st_ in
            (strategy_of[r["host"]] for r in results if r["host"] in strategy_of))),
        "resolver": resolver_used,
        "resolver_fallback_reason": fallback_reason if resolver_used == "builtin" else None,
        "http_probe": http_status,
        "http_rows": len(http) if http is not None else 0,
        "out_dir": os.path.abspath(out_dir),
        "report": os.path.abspath(os.path.join(out_dir, "report.md")),
    }
    if pipeline_files:
        summary["pipeline_files"] = {k: os.path.abspath(os.path.join(out_dir, v))
                                     for k, v in pipeline_files.items()}
        new_file = pipeline_files.get("new", pipeline_files["raw"])
        print("\n=== Permutation Scan Complete ===\n"
              f"Target: {root}\n"
              f"Input subdomains: {len(corpus.hosts)}\n"
              f"Permutations generated: {len(ordered)}\n"
              f"Resolved: {'n/a (--no-resolve)' if args.no_resolve else len(results)}\n"
              f"NEW discoveries: {'n/a (--no-resolve)' if args.no_resolve else len(results)}\n\n"
              f"Output: {os.path.abspath(os.path.join(out_dir, new_file))}\n", file=sys.stderr)
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


async def _run_dns(cand_hosts, corpus, resolvers, args):
    client = DNSClient(resolvers, concurrency=args.concurrency, timeout=args.timeout, retries=args.retries)
    await client.start()
    try:
        zones = sorted({h.split(".", 1)[1] for h in cand_hosts})
        if len(zones) > 60:
            zc = Counter(h.split(".", 1)[1] for h in cand_hosts)
            zones = [z for z, _ in zc.most_common(60)]
        print(f"[*] wildcard-checking {len(zones)} zone(s)", file=sys.stderr)
        wildcards = await detect_wildcards(client, zones)
        wc_zones = [z for z, v in wildcards.items() if v]
        if wc_zones:
            print(f"[!] wildcard DNS on: {', '.join(wc_zones[:10])}", file=sys.stderr)
        return await resolve_all(client, cand_hosts, wildcards)
    finally:
        client.close()


if __name__ == "__main__":
    main()
