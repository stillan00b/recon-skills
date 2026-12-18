#!/usr/bin/env python3
"""Download the prebuilt dnsx release binary for this OS/arch (Python 3 stdlib only).

Used when `go install` is not possible. Reads the latest release of
projectdiscovery/dnsx from the GitHub API, picks the zip for this platform, and
extracts the dnsx binary into --dest (default: ~/.local/bin). Prints the full path
of the binary on success; exits 1 with the reason on stderr on failure.

  python3 get_dnsx.py --dest recon/<project>/.tools
"""
import argparse
import io
import json
import os
import platform
import stat
import sys
import urllib.request
import zipfile

API = "https://api.github.com/repos/projectdiscovery/dnsx/releases/latest"
UA = {"User-Agent": "recon-skill-installer", "Accept": "application/vnd.github+json"}


def platform_tags():
    system = platform.system().lower()
    os_tags = {"windows": ["windows"], "darwin": ["macos", "darwin"], "linux": ["linux"]}.get(system)
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        arch = "amd64"
    elif machine in ("arm64", "aarch64"):
        arch = "arm64"
    elif machine in ("i386", "i686", "x86"):
        arch = "386"
    elif machine.startswith("arm"):
        arch = "arm"
    else:
        arch = machine
    return os_tags, arch


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dest", default=os.path.join(os.path.expanduser("~"), ".local", "bin"))
    args = ap.parse_args()

    os_tags, arch = platform_tags()
    if not os_tags:
        print("unsupported OS: " + platform.system(), file=sys.stderr)
        return 1
    try:
        release = json.loads(fetch(API).decode("utf-8"))
        asset = None
        for a in release.get("assets", []):
            name = a.get("name", "").lower()
            if name.endswith("_" + arch + ".zip") and any("_" + t + "_" in name for t in os_tags):
                asset = a
                break
        if asset is None:
            print("no dnsx release asset for %s/%s in %s" % (os_tags[0], arch, release.get("tag_name")), file=sys.stderr)
            return 1
        archive = zipfile.ZipFile(io.BytesIO(fetch(asset["browser_download_url"])))
        binary = "dnsx.exe" if os_tags[0] == "windows" else "dnsx"
        member = next((n for n in archive.namelist() if os.path.basename(n) == binary), None)
        if member is None:
            print("binary %s not found inside %s" % (binary, asset["name"]), file=sys.stderr)
            return 1
        os.makedirs(args.dest, exist_ok=True)
        target = os.path.join(os.path.abspath(args.dest), binary)
        with open(target, "wb") as fh:
            fh.write(archive.read(member))
        if os_tags[0] != "windows":
            os.chmod(target, os.stat(target).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except Exception as exc:  # network, API rate limit, bad zip, permissions
        print("dnsx release download failed: %s" % exc, file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
