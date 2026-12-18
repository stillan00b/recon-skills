#!/usr/bin/env python3
"""Report which mandatory passive subdomain engines and API-key env vars are ready.

Usage: python scripts/check_tools.py [--tools-dir DIR ...]

Every engine listed here is mandatory. The output separates two different problems:
  [MISSING TOOL]  binary not found  -> run the printed auto-install command, then re-run this check
  [KEY NOT SET]   env var not set   -> that engine is logged not-performed with reason "<VAR> not set"

Binaries are looked up on PATH, in the Go bin folder (GOBIN, GOPATH/bin, ~/go/bin),
in ~/.local/bin and in every --tools-dir given (e.g. recon/<project>/.tools).
When a binary is found outside PATH its full path is printed: call it by that path.

Always exits 0: read the [MISSING TOOL] / [KEY NOT SET] lines and the Summary block.
Stdlib only; works on Linux, macOS and Windows.
"""
import argparse
import os
import shutil
import subprocess
import sys

# (binary, engine label, auto-install command)
TOOLS = [
    ("subfinder", "engine 1 (primary)",
     "go install -v github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest"),
    ("github-subdomains", "GitHub code search",
     "go install -v github.com/gwen001/github-subdomains@latest"),
    ("gitlab-subdomains", "GitLab code search",
     "go install -v github.com/gwen001/gitlab-subdomains@latest"),
    ("chaos", "ProjectDiscovery chaos",
     "go install -v github.com/projectdiscovery/chaos-client/cmd/chaos@latest"),
    ("assetfinder", "assetfinder",
     "go install -v github.com/tomnomnom/assetfinder@latest"),
    ("amass", "amass passive",
     "go install -v github.com/owasp-amass/amass/v4/...@master  (or: brew install amass / "
     "release binary from https://github.com/owasp-amass/amass/releases/latest)"),
]

GO_INSTALL = ("winget install -e --id GoLang.Go (Windows) / brew install go (macOS) / "
              "sudo -n apt-get install -y golang-go, or the go.dev/dl tarball into ~/.local (Linux)")

# (env var, engine that needs it, how to get it)
ENV_VARS = [
    ("GITHUB_TOKEN", "github-subdomains",
     "GitHub personal access token, no scopes needed: https://github.com/settings/tokens"),
    ("GITLAB_TOKEN", "gitlab-subdomains",
     "GitLab personal access token with read_api: https://gitlab.com/-/user_settings/personal_access_tokens"),
    ("PDCP_API_KEY", "chaos",
     "free ProjectDiscovery Cloud Platform key: https://cloud.projectdiscovery.io"),
]


def go_bin_dirs(go_path):
    dirs = []
    if os.environ.get("GOBIN"):
        dirs.append(os.environ["GOBIN"])
    for gp in os.environ.get("GOPATH", "").split(os.pathsep):
        if gp:
            dirs.append(os.path.join(gp, "bin"))
    if go_path:
        try:
            out = subprocess.run([go_path, "env", "GOPATH"], capture_output=True, text=True, timeout=20)
            for gp in out.stdout.strip().split(os.pathsep):
                if gp:
                    dirs.append(os.path.join(gp, "bin"))
        except Exception:
            pass
    home = os.path.expanduser("~")
    dirs.append(os.path.join(home, "go", "bin"))
    dirs.append(os.path.join(home, ".local", "bin"))
    return dirs


def find(name, extra_dirs):
    """Return (path, on_path)."""
    path = shutil.which(name)
    if path:
        return path, True
    seen = set()
    for d in extra_dirs:
        if not d or d in seen:
            continue
        seen.add(d)
        path = shutil.which(name, path=d)
        if path:
            return path, False
    return None, False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tools-dir", action="append", default=[],
                    help="extra folder to search for binaries (repeatable), e.g. recon/<project>/.tools")
    args = ap.parse_args()

    go_path, _ = find("go", [os.path.join(os.path.expanduser("~"), ".local", "go", "bin"),
                             "/usr/local/go/bin", r"C:\Program Files\Go\bin"])
    extra = list(args.tools_dir) + go_bin_dirs(go_path)

    missing, off_path, unset = [], [], []

    print("Runtimes:")
    print(f"  [OK]           {'python':<18} {sys.executable}")
    if go_path:
        print(f"  [OK]           {'go':<18} {go_path}")
    else:
        print(f"  [MISSING TOOL] {'go':<18} needed to auto-install the engines; auto-install: {GO_INSTALL}")

    print("Engines (all mandatory):")
    for name, label, install in TOOLS:
        path, on_path = find(name, extra)
        if path:
            note = "" if on_path else "  (not on PATH: call it by this full path)"
            print(f"  [OK]           {name:<18} {path}{note}")
            if not on_path:
                off_path.append(name)
        else:
            missing.append(name)
            print(f"  [MISSING TOOL] {name:<18} {label}; auto-install: {install}")
    print(f"  [OK]           {'crt.sh':<18} scripts/crtsh.py (Python stdlib, no binary needed)")

    print("API keys (environment variables; values are never shown):")
    for var, engine, how in ENV_VARS:
        if os.environ.get(var):
            print(f"  [KEY SET]      {var:<18} used by {engine}")
        else:
            unset.append(var)
            print(f"  [KEY NOT SET]  {var:<18} {engine} will be logged not-performed "
                  f"(\"{var} not set\"); get one: {how}")

    print("subfinder provider keys: add them to provider-config.yaml to raise coverage "
          "(Linux/macOS: ~/.config/subfinder/, Windows: %USERPROFILE%\\.config\\subfinder\\).")

    print("Summary:")
    print(f"  MISSING TOOLS ({len(missing)}): {', '.join(missing) if missing else 'none'}"
          + ("  -> auto-install each one now, then re-run this check" if missing else ""))
    print(f"  KEYS NOT SET  ({len(unset)}): {', '.join(unset) if unset else 'none'}"
          + ("  -> log each affected engine not-performed, tell the user, continue" if unset else ""))
    if off_path:
        print(f"  FOUND OUTSIDE PATH: {', '.join(off_path)}  -> use the full paths printed above")
    return 0


if __name__ == "__main__":
    sys.exit(main())
