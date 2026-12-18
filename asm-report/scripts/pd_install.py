#!/usr/bin/env python3
"""pd_install.py - install missing ProjectDiscovery tools (subfinder, dnsx, httpx) without
asking. Python 3 stdlib only; Linux, macOS and Windows.

Per tool, in order, stopping at the first that works:
  1. already present in --tools-dir or the Go bin dir (version check passes) -> nothing to do
  2. `go install -v <module>@latest` when Go is on PATH (binary lands in $(go env GOPATH)/bin)
  3. download the prebuilt release zip for this OS/arch from the tool's GitHub releases
     and unpack the binary into --tools-dir (user-writable, no admin rights needed)

Usage (from the skill folder):
    python3 scripts/pd_install.py subfinder dnsx httpx --tools-dir recon/<project>/.tools

Prints one line per tool:  INSTALL <tool>: <command tried> -> <result> | path=<full path>
Copy that line into the ledger's --install value, then call the tool by the printed path
(set PD_BIN_DIR to its folder; for httpx also set HTTPX_BIN to the printed path).
Exit code 0 when every requested tool works afterwards, 1 otherwise.
"""
import argparse
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile

MODULES = {
    "subfinder": "github.com/projectdiscovery/subfinder/v2/cmd/subfinder",
    "dnsx": "github.com/projectdiscovery/dnsx/cmd/dnsx",
    "httpx": "github.com/projectdiscovery/httpx/cmd/httpx",
}
EXE = ".exe" if os.name == "nt" else ""


def works(path):
    """True when `<path> -version` runs (ProjectDiscovery tools print the version to stderr)."""
    if not path or not os.path.isfile(path):
        return False
    try:
        r = subprocess.run([path, "-version"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and "version" in r.stdout.lower()


def go_bin_dir():
    go = shutil.which("go")
    if go:
        try:
            out = subprocess.run([go, "env", "GOPATH"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, timeout=60).stdout.strip()
            if out:
                return os.path.join(out.split(os.pathsep)[0], "bin")
        except (OSError, subprocess.SubprocessError):
            pass
    return os.path.join(os.path.expanduser("~"), "go", "bin")


def go_install(tool):
    go = shutil.which("go")
    cmd = f"go install -v {MODULES[tool]}@latest"
    if not go:
        return None, f"{cmd} -> not tried: go not on PATH"
    try:
        r = subprocess.run([go, "install", "-v", MODULES[tool] + "@latest"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           errors="replace", timeout=1200)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{cmd} -> failed: {exc}"
    path = os.path.join(go_bin_dir(), tool + EXE)
    if r.returncode == 0 and works(path):
        return path, f"{cmd} -> ok"
    tail = " ".join(r.stdout.strip().splitlines()[-2:])[:200]
    return None, f"{cmd} -> failed (exit {r.returncode}): {tail}"


def release_install(tool, tools_dir):
    os_name = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(platform.system())
    mach = platform.machine().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64",
            "i386": "386", "i686": "386", "x86": "386"}.get(mach)
    what = f"download {tool} release zip ({os_name}/{arch}) into {tools_dir}"
    if not os_name or not arch:
        return None, f"{what} -> failed: unsupported platform {platform.system()}/{mach}"
    try:
        api = f"https://api.github.com/repos/projectdiscovery/{tool}/releases/latest"
        req = urllib.request.Request(api, headers={"User-Agent": "pd-install", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            rel = json.loads(resp.read().decode("utf-8", "replace"))
        want = f"_{os_name}_{arch}.zip"
        url = next((a["browser_download_url"] for a in rel.get("assets", [])
                    if a.get("name", "").lower().endswith(want)), None)
        if not url:
            return None, f"{what} -> failed: no asset ending {want} in release {rel.get('tag_name')}"
        req = urllib.request.Request(url, headers={"User-Agent": "pd-install"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            blob = resp.read()
        os.makedirs(tools_dir, exist_ok=True)
        dest = os.path.join(tools_dir, tool + EXE)
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            member = next((n for n in zf.namelist()
                           if os.path.basename(n).lower() == (tool + EXE).lower()), None)
            if not member:
                return None, f"{what} -> failed: {tool + EXE} not inside {url}"
            with zf.open(member) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
        if os.name != "nt":
            os.chmod(dest, 0o755)
        if works(dest):
            return dest, f"{what} -> ok ({rel.get('tag_name')})"
        return None, f"{what} -> failed: {dest} does not run"
    except Exception as exc:  # network, zip, permissions: report, never raise
        return None, f"{what} -> failed: {exc}"


def main():
    ap = argparse.ArgumentParser(description="Install missing ProjectDiscovery tools (go install, else release binary)")
    ap.add_argument("tools", nargs="+", choices=sorted(MODULES), help="tools to install")
    ap.add_argument("--tools-dir", default=os.path.join(os.path.expanduser("~"), ".local", "bin"),
                    help="user-writable folder for downloaded binaries (use recon/<project>/.tools)")
    a = ap.parse_args()
    tools_dir = os.path.abspath(a.tools_dir)

    ok = True
    for tool in a.tools:
        present = next((p for p in (os.path.join(tools_dir, tool + EXE),
                                    os.path.join(go_bin_dir(), tool + EXE)) if works(p)), None)
        if present:
            print(f"INSTALL {tool}: none needed -> already works | path={present}")
            continue
        path, tried = go_install(tool)
        if not path:
            path, tried2 = release_install(tool, tools_dir)
            tried = tried + "; " + tried2
        if path:
            print(f"INSTALL {tool}: {tried} | path={path}")
        else:
            ok = False
            print(f"INSTALL {tool}: {tried} | path=NONE")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
