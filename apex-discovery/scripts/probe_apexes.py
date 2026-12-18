#!/usr/bin/env python3
"""Minimal stdlib fallback for probing candidate apex domains when ProjectDiscovery
httpx is not available.

For each host in the input file (one per line) it resolves the IPs, tries
https:// then http://, and records status code, redirect Location header (redirects
are not followed), <title>, Server header and the TLS certificate
subject/issuer organisation and SANs (only for certificates that validate).
Output is JSON Lines (one object per host), similar in spirit to `httpx -json`.

Usage:
    python3 scripts/probe_apexes.py -i <outdir>/candidates-raw.txt -o <outdir>/candidates-probe.jsonl
Options:
    --timeout SECONDS   per-request timeout (default 10)
    --threads N         concurrent hosts (default 20)
"""
import argparse
import concurrent.futures
import json
import re
import socket
import ssl
import sys
import urllib.error
import urllib.request

TITLE_RE = re.compile(rb"<title[^>]*>(.*?)</title>", re.I | re.S)
UA = "Mozilla/5.0 (compatible; apex-discovery-probe/1.0)"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # keep 3xx responses visible
        return None


def resolve(host):
    try:
        return sorted({ai[4][0] for ai in socket.getaddrinfo(host, None)})
    except socket.gaierror:
        return []


def cert_info(host, timeout):
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert()
    except (OSError, ssl.SSLError):
        return None

    def flat(name):
        out = {}
        for rdn in name or ():
            for key, val in rdn:
                out[key] = val
        return out

    subj, iss = flat(cert.get("subject")), flat(cert.get("issuer"))
    sans = [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
    return {
        "subject_cn": subj.get("commonName"),
        "subject_org": subj.get("organizationName"),
        "issuer_org": iss.get("organizationName"),
        "san": sans[:50],
    }


def fetch(url, timeout):
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        resp = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as err:  # 3xx/4xx/5xx still carry useful data
        resp = err
    body = resp.read(65536) if hasattr(resp, "read") else b""
    title = None
    match = TITLE_RE.search(body or b"")
    if match:
        title = re.sub(r"\s+", " ", match.group(1).decode("utf-8", "replace")).strip()[:200]
    return {
        "url": url,
        "status_code": resp.status if hasattr(resp, "status") else resp.code,
        "location": resp.headers.get("Location"),
        "server": resp.headers.get("Server"),
        "title": title,
    }


def probe(host, timeout):
    result = {"input": host, "a": resolve(host)}
    if not result["a"]:
        result["error"] = "no DNS resolution"
        return result
    for scheme in ("https", "http"):
        try:
            result.update(fetch(f"{scheme}://{host}/", timeout))
            break
        except Exception as exc:  # noqa: BLE001 - record and try next scheme
            result["error"] = f"{scheme}: {exc}"
    else:
        return result
    result.pop("error", None)
    result["tls"] = cert_info(host, timeout)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-i", "--input", required=True, help="file with one host per line")
    ap.add_argument("-o", "--output", required=True, help="JSON Lines output file")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--threads", type=int, default=20)
    args = ap.parse_args()

    with open(args.input, encoding="utf-8-sig") as fh:  # tolerate a BOM from PowerShell
        hosts = sorted({ln.strip().lower().rstrip(".") for ln in fh if ln.strip() and not ln.startswith("#")})

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.threads) as pool, \
            open(args.output, "w", encoding="utf-8") as out:
        for res in pool.map(lambda h: probe(h, args.timeout), hosts):
            out.write(json.dumps(res) + "\n")
            print(f"{res['input']}\t{res.get('status_code', '-')}\t{res.get('title') or ''}", file=sys.stderr)


if __name__ == "__main__":
    main()
