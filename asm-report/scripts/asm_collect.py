#!/usr/bin/env python3
"""asm_collect.py - fast, passive-only external attack-surface collection for the
ARCANUM ASM report. Python 3 stdlib only; works on Linux, macOS and Windows.
(Windows PowerShell sibling: asm-collect.ps1 - same pipeline, same outputs.)

Pipeline:  subfinder (passive) + crt.sh  ->  dnsx (resolve)  ->  httpx (probe)
Output:    <outdir>/subs.txt, resolved.txt, httpx.jsonl (one JSON object per probed URL)
           <outdir>/collect-status.json (status, count and reason per source/tool:
           subfinder-provider-keys, subfinder, crt.sh, dnsx, httpx) - copy every entry
           into the run ledger.
No brute force, permutation, ffuf, nuclei or screenshots.

Every source runs on every call. A source that is missing or fails is recorded in
collect-status.json and the pipeline continues with what it has (no dnsx -> httpx probes
subs.txt directly). The script always writes all four files and exits 0.

Usage (from the skill folder):
    python3 scripts/asm_collect.py -d <apex> -o recon/<project>/asm/<apex>
    # parameters: --bin-dir DIR  --httpx PATH  --resolvers 1.1.1.1,8.8.8.8,9.9.9.9  --timeout 8

Tools are found in --bin-dir, then $PD_BIN_DIR, then PATH. The Python package `httpx`
also installs an `httpx` command; this script skips candidates that look like it.
Override with --httpx or $HTTPX_BIN pointing at the ProjectDiscovery binary
(usually ~/go/bin/httpx).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

PY_HTTPX = re.compile(r"(?i)python|pipx|site-packages|[\\/]Scripts[\\/]|\.venv|[\\/]venv[\\/]")


def looks_like_python_httpx(path):
    """The Python httpx CLI is a tiny console-script shim (pip/pipx, often in
    ~/.local/bin); ProjectDiscovery httpx is a Go binary of tens of MB."""
    if PY_HTTPX.search(path):
        return True
    try:
        return os.path.getsize(os.path.realpath(path)) < 1_000_000
    except OSError:
        return False


def find_tool(name, bin_dir, explicit=None):
    """Return the tool path, or None when it cannot be found (the caller records that)."""
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        print(f"    (warning: {name} not found at {explicit!r}; searching bin dir and PATH)")
    exe = name + (".exe" if os.name == "nt" else "")
    if bin_dir:
        for cand in (exe, name):
            p = os.path.join(bin_dir, cand)
            if os.path.isfile(p):
                return p
    # Walk PATH ourselves so the Python httpx CLI can be skipped.
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = shutil.which(name, path=d) if d else None
        if not p:
            continue
        if name == "httpx" and looks_like_python_httpx(p):
            continue
        return p
    gobin = os.path.join(os.path.expanduser("~"), "go", "bin", exe)
    if os.path.isfile(gobin):
        return gobin
    return None


def missing_reason(name):
    return (f"{name} not found in --bin-dir, PD_BIN_DIR, PATH or ~/go/bin "
            f"(install: python3 scripts/pd_install.py {name})")


def run(cmd):
    """Run a tool; return (stdout lines, error text or '')."""
    # stdin=DEVNULL: dnsx/httpx also read stdin and hang forever under a non-interactive runner.
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        return [], f"could not start {os.path.basename(cmd[0])}: {exc}"
    err = ""
    if r.returncode != 0:
        err = f"{os.path.basename(cmd[0])} exited {r.returncode}: {r.stderr.strip()[:300]}"
        print(f"    (warning: {err})")
    return [ln.strip().lstrip("\ufeff") for ln in r.stdout.splitlines() if ln.strip()], err


def crtsh_once(domain, timeout=30):
    url = "https://crt.sh/?q=" + urllib.parse.quote("%." + domain) + "&output=json"
    req = urllib.request.Request(url, headers={"User-Agent": "asm-report-collector"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace") or "[]")
    out = []
    for row in data:
        for n in str(row.get("name_value", "")).split("\n"):
            n = n.strip().lower()
            if n.startswith("*."):
                n = n[2:]
            if n == domain or n.endswith("." + domain):
                out.append(n)
    return out


def crtsh(domain, attempts=3):
    """crt.sh is often slow or returns 5xx: retry before recording a failure."""
    last = None
    for i in range(attempts):
        try:
            return crtsh_once(domain)
        except Exception as exc:
            last = exc
            if i + 1 < attempts:
                time.sleep(5 * (i + 1))
    raise last


def provider_keys():
    """Count API-key entries in subfinder's provider-config.yaml (values are never printed)."""
    home = os.path.expanduser("~")
    cands = [os.path.join(home, ".config", "subfinder", "provider-config.yaml"),
             os.path.join(home, "Library", "Application Support", "subfinder", "provider-config.yaml")]
    if os.environ.get("APPDATA"):
        cands.append(os.path.join(os.environ["APPDATA"], "subfinder", "provider-config.yaml"))
    for p in cands:
        if os.path.isfile(p):
            with open(p, encoding="utf-8-sig", errors="replace") as fh:
                n = sum(1 for ln in fh if re.match(r"\s*-\s*\S", ln))
            return p, n
    return None, 0


def entry(status, count=None, reason="", outputs=None):
    return {"status": status, "count": count, "reason": reason, "outputs": outputs or []}


def write_lines(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + ("\n" if lines else ""))


def main():
    ap = argparse.ArgumentParser(description="Passive ASM collection: subfinder + crt.sh -> dnsx -> httpx")
    ap.add_argument("-d", "--domain", required=True, help="apex domain to sweep, e.g. <apex>")
    ap.add_argument("-o", "--outdir", required=True, help="output directory (created if missing)")
    ap.add_argument("--timeout", type=int, default=8, help="httpx per-request timeout (s)")
    ap.add_argument("--bin-dir", default=os.environ.get("PD_BIN_DIR"), help="dir holding subfinder/dnsx/httpx")
    ap.add_argument("--httpx", default=os.environ.get("HTTPX_BIN"), help="explicit path to ProjectDiscovery httpx")
    ap.add_argument("--resolvers", default="1.1.1.1,8.8.8.8,9.9.9.9", help="comma-separated resolvers for dnsx")
    a = ap.parse_args()

    domain = a.domain.strip().lower().rstrip(".")
    subfinder = find_tool("subfinder", a.bin_dir)
    dnsx = find_tool("dnsx", a.bin_dir)
    httpx = find_tool("httpx", a.bin_dir, a.httpx)
    print(f"[*] tools: {subfinder} | {dnsx} | {httpx}")

    os.makedirs(a.outdir, exist_ok=True)
    subs_file = os.path.join(a.outdir, "subs.txt")
    resolved_file = os.path.join(a.outdir, "resolved.txt")
    httpx_file = os.path.join(a.outdir, "httpx.jsonl")
    status_file = os.path.join(a.outdir, "collect-status.json")
    st = {}

    cfg, nkeys = provider_keys()
    if nkeys:
        st["subfinder-provider-keys"] = entry("done", nkeys, outputs=[cfg])
    else:
        st["subfinder-provider-keys"] = entry(
            "not-performed", 0,
            "no API keys in subfinder provider-config.yaml: keyed passive sources were not queried "
            "(add keys under each source name in " + (cfg or "$HOME/.config/subfinder/provider-config.yaml") + ")")

    print(f"[*] 1/3 Passive subdomain enumeration (subfinder + crt.sh) for {domain}")
    names = []
    if subfinder:
        got, err = run([subfinder, "-d", domain, "-all", "-silent"])
        names += got
        st["subfinder"] = (entry("failed", 0, err) if err and not got
                           else entry("done", len(got), err, [subs_file]))
    else:
        st["subfinder"] = entry("not-performed", None, missing_reason("subfinder"))
    try:
        got = crtsh(domain)
        names += got
        st["crt.sh"] = entry("done", len(got), outputs=[subs_file])
    except Exception as exc:  # never fatal: recorded, pipeline continues
        st["crt.sh"] = entry("failed", 0, f"crt.sh query failed after 3 attempts: {exc}")
        print(f"    (crt.sh failed: {exc})")
    names.append(domain)  # always include the apex itself
    uniq = sorted({n.strip().lower() for n in names if n.strip()})
    write_lines(subs_file, uniq)
    print(f"    -> {len(uniq)} unique candidate names")

    print("[*] 2/3 Resolving (dnsx)")
    resolved, probe_input = [], subs_file
    if dnsx:
        resolved, err = run([dnsx, "-l", subs_file, "-silent", "-r", a.resolvers, "-retry", "2"])
        if err and not resolved:
            st["dnsx"] = entry("failed", 0, err + "; httpx probes subs.txt directly")
        else:
            st["dnsx"] = entry("done", len(resolved), err, [resolved_file])
            probe_input = resolved_file
    else:
        st["dnsx"] = entry("not-performed", None,
                           missing_reason("dnsx") + "; httpx probes subs.txt directly")
    write_lines(resolved_file, resolved)
    print(f"    -> {len(resolved)} resolve")

    print("[*] 3/3 Probing live hosts (httpx: status, title, tech, IP, CNAME, server, TLS)")
    rows = []
    if not httpx:
        st["httpx"] = entry("not-performed", None, missing_reason("httpx"))
    elif probe_input == resolved_file and not resolved:
        st["httpx"] = entry("not-performed", 0, "dnsx resolved 0 names: nothing to probe")
    else:
        rows, err = run([httpx, "-l", probe_input, "-json", "-silent",
                         "-status-code", "-title", "-tech-detect", "-ip", "-cname", "-web-server",
                         "-tls-grab", "-follow-redirects", "-timeout", str(a.timeout),
                         "-rate-limit", "150"])
        rows = [r for r in rows if r.startswith("{")]
        st["httpx"] = (entry("failed", 0, err) if err and not rows
                       else entry("done", len(rows), err, [httpx_file]))
    write_lines(httpx_file, rows)
    print(f"    -> {len(rows)} httpx rows (dedupe by hostname before quoting a live-host count)")

    with open(status_file, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"domain": domain, "sources": st}, fh, indent=2)
        fh.write("\n")

    print("\nDONE. Artifacts:")
    print(f"  subs:     {subs_file}")
    print(f"  resolved: {resolved_file}")
    print(f"  httpx:    {httpx_file}   (feed this to the ASM report)")
    print(f"  status:   {status_file}   (one ledger entry per source below)")
    for name, e in st.items():
        line = f"  {name:24} {e['status']}"
        if e["count"] is not None:
            line += f"  count={e['count']}"
        if e["reason"]:
            line += f"  reason: {e['reason']}"
        print(line)


if __name__ == "__main__":
    main()
