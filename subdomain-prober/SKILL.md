---
name: subdomain-prober
description: Web server probing step for subdomain recon (step 4 of the recon funnel, normally driven by subdomain-orchestrator once per owned apex). USE WHEN you have a list of subdomains and need to probe them with ProjectDiscovery httpx to find live webservers on common and non-default web ports (80, 443, 8080, 8443, 4443, 8888), capturing status codes, page titles, web server, IP/ASN, technologies, CNAME records and TLS certificate data, then split the results into live / 200 / redirect / auth-required / interesting lists and a summary report. Every step is mandatory; a missing httpx or Python is auto-installed, and anything that still cannot run is logged to the run ledger as not-performed while the run continues. Writes to recon/<project>/subs/<apex> by default. Cross-platform (Linux, macOS, Windows); results parsed with a bundled Python script.
---

## Checklist

Run these in order for each target apex. Every item is performed on every run and every item writes to the run ledger.

- [ ] 1. Confirm inputs and scope: `<target>` (the apex), the subdomain list `<subs>` (one host per line) and `<outdir>` (default `recon/<project>/subs/<apex>`; an explicit outdir wins); confirm the hosts are in scope for the program and remove any host whose scope is not confirmed (log each removal)
- [ ] 2. Prerequisites + auto-install: Python 3 works (else install it); resolve the httpx binary (`$HTTPX_BIN` if set, else `httpx`) and confirm it is ProjectDiscovery's, not the Python `httpx` client; when it is missing or the wrong one, install it (`go install`, else the release binary into `recon/<project>/.tools/`, else install Go and `go install`), set `HTTPX_BIN` for the run and re-check
- [ ] 3. Build the probe input: trim, de-duplicate and write `<outdir>/<target>-probe-input.txt` without a BOM; count the hosts
- [ ] 4. ASN enrichment (`-asn`): check `PDCP_API_KEY`; when it is set, `-asn` is part of the step 5 run; when it is not set, log "asn enrichment" as not-performed, tell the user how to get the key, and run step 5 without `-asn`
- [ ] 5. Probe with httpx across ports 80,443,8080,8443,4443,8888 with `-cname` (CNAME records) and `-tls-grab` (TLS certificate data), plus IP, web server, title, technology detection, redirect location, status code and content length, to JSON lines at `<outdir>/<target>-live.json` (re-run with `-resume` when a run was interrupted)
- [ ] 6. Triage with `scripts/parse_httpx.py`: write the live / live-clean / 200 / redirects / auth-required / interesting lists and print the summary report (inline bash/PowerShell fallback when Python cannot be installed)
- [ ] 7. Review, three passes written to `<outdir>/<target>-probe-review.md`: (a) `<target>-interesting.txt` (admin/staging/dev/login/API titles or hostnames, non-default ports, debug indicators), (b) CNAMEs pointing at third-party services, (c) TLS certificates that are expired, self-signed or issued for other names
- [ ] 8. Hand off: report the summary, the review notes and the output file paths to the user or the calling skill (subdomain-orchestrator; asm-report reads `<target>-live.json` later)
- [ ] 9. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every checklist step, flag and technique above is mandatory and is performed on every run, in order, per target.
- A tool that is missing, broken or the wrong program is installed without asking (commands under Prerequisites), then its version check is re-run and the step is retried.
- If it still fails (install failed, key not set, service down, step errored), the run does NOT stop: write a ledger entry with status `failed` or `not-performed`, the concrete reason and the install attempt; tell the user at once in one line; continue with the next step.
- The one-line message: `NOT PERFORMED: subdomain-prober / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`
- A step is conditional only on an objective input fact (the input list has 0 hosts, no `<target>-live.json` exists, `PDCP_API_KEY` is not set); when that blocks it, it is logged as not-performed with that reason.
- Ledger command (one entry per checklist step AND one per tool/technique inside a step, per target; Windows: `python` or `py -3`):
  ```
  python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill subdomain-prober \
      --target <target> --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
- `--step` starts with the checklist item's number. Status `done` requires the output file to exist: pass `--outputs` and `--count` (steps 1, 2 and 9 write no file and omit `--outputs`). A tool that ran and found nothing is `done` with `--count 0`, not a failure.
- Scope safety stays: hosts whose scope is not confirmed are not probed; each is logged as not-performed with reason "scope not confirmed for <host>" and the run continues with the rest.
- Only two things stop this skill: no target given, or the target is not authorized / not in scope.

# subdomain-prober

Takes a list of subdomains, probes them with ProjectDiscovery httpx to find live webservers, and produces triage lists (status-code buckets, interesting hosts) plus a short report.

Place in the recon funnel: 1 recon-acquisition-search -> 2 apex-discovery (consolidates every `recon/<project>/*/apexes-owned.txt`) -> 3 pivots (reverse-whois-recon, cert-recon, asn-recon, recon-tenant-domains) -> 4 subdomain-orchestrator once per owned apex (drives subdomain-passive, subdomain-brute, subdomain-permutations, subdomain-prober) -> 5 asm-report reads `recon/<project>/`. This skill is the probe phase of step 4.

## Prerequisites

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3.8+ (stdlib only; runs `scripts/parse_httpx.py` and `scripts/ledger.py`) | `python3 --version` (Windows: `python --version` or `py -3 --version`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements` (else `scoop install python` / `choco install python -y`). macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`) | Log not-performed with reason, tell the user, continue. Lost: the bundled parser; step 6 uses the inline fallback and ledger entries are appended by hand (see "Ledger without Python") |
| ProjectDiscovery httpx (Go binary) | `"${HTTPX_BIN:-httpx}" -version` (output must mention `projectdiscovery` or `Current Version`) | Any OS, Go present: `go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest`, then `HTTPX_BIN=$(go env GOPATH)/bin/httpx`. Else release binary for the OS/arch from https://github.com/projectdiscovery/httpx/releases/latest unzipped into `recon/<project>/.tools/`, then `HTTPX_BIN` = that full path. Else install Go (next row) and `go install`. Full commands in step 2 | Log not-performed with reason, tell the user, continue. Lost: the whole probe; steps 5, 6 and 7 are logged not-performed and no `<target>-live*` files are produced |
| Go toolchain (used to build httpx) | `go version` | Windows: `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements` (else `scoop install go` / `choco install golang -y`). macOS: `brew install go`. Linux: `sudo -n apt-get install -y golang-go` (or `sudo -n dnf install -y golang` / `sudo -n pacman -S --noconfirm go`), else the tarball from https://go.dev/dl/ unpacked into `$HOME/.local` | Record the attempt in the httpx entry's `--install`, tell the user, continue with the release-binary route. Lost: nothing while the release binary works |
| `PDCP_API_KEY` environment variable (ProjectDiscovery cloud key, used by `-asn`) | bash: `[ -n "$PDCP_API_KEY" ]`; PowerShell: `[bool]$env:PDCP_API_KEY` | Nothing to install. The key is free: sign in at https://cloud.projectdiscovery.io, copy the API key, then `export PDCP_API_KEY=...` / `$env:PDCP_API_KEY = '...'` (environment only, never on the command line) | Log "asn enrichment" not-performed with reason "PDCP_API_KEY not set", tell the user, continue. Lost: the `asn` field (network clustering of hosts) |
| `curl` and `unzip` (release-binary route on bash) | `curl --version`, `unzip -v` | Linux: `sudo -n apt-get install -y curl unzip`. macOS: preinstalled. Windows: PowerShell `Invoke-WebRequest` / `Expand-Archive` are built in. When `unzip` is absent `python3 -m zipfile -e` does the same job | Log not-performed with reason, tell the user, continue. Lost: the release-binary route; the `go install` route is still tried |

`sudo -n` never prompts: when it fails, that install attempt failed; record it and move to the next route. After any install, re-run the Check column command.

Name clash: the Python HTTP library `httpx` also installs an `httpx` command. Always run httpx as **`$HTTPX_BIN` if that environment variable is set, else `httpx`**. When `-version` does not print ProjectDiscovery's banner/version, the binary on PATH is the Python client: treat httpx as missing, run the auto-install in step 2 and set `HTTPX_BIN` to the Go binary's full path (typically `~/go/bin/httpx` on Linux/macOS, `%USERPROFILE%\go\bin\httpx.exe` on Windows, or `recon/<project>/.tools/httpx[.exe]`).

No wordlists are needed.

## Input

```
Target: <target>            the apex, e.g. <apex> (used as the file prefix)
Input subdomains: <subs>    text file, one hostname per line
Output directory: <outdir>  default recon/<project>/subs/<apex>
```

`<project>` defaults to the target's slug (company or root domain). When subdomain-orchestrator calls this skill it passes its own `<target>` and `<outdir>` (also `recon/<project>/subs/<apex>`); use them as given. An explicit user-supplied outdir always wins.

## Workflow

Run the commands from the working directory that contains `recon/` (httpx writes its `resume.cfg` there). `<skill-dir>` is this skill's folder; the scripts are `<skill-dir>/scripts/parse_httpx.py` and `<skill-dir>/scripts/ledger.py`. Replace the placeholders; quote paths that contain spaces. Windows: `python` or `py -3` wherever `python3` appears.

Ledger entries this skill writes for each target (step 9 checks all of them exist):

| `--step` | `--tool` | `--outputs` / `--count` |
|---|---|---|
| `1 inputs and scope` | `operator` | count = hosts removed as out of scope |
| `2 prerequisites python` | `python` | none |
| `2 prerequisites httpx` | `httpx` | the resolved binary path |
| `3 probe input` | `sort-dedupe` | `<target>-probe-input.txt`, count = hosts |
| `4 asn enrichment` | `httpx -asn` | `<target>-live.json`, count = records with an `asn` field |
| `5 probe` | `httpx` | `<target>-live.json`, count = records |
| `5 cname` | `httpx -cname` | `<target>-live.json`, count = records with a `cname` field |
| `5 tls-grab` | `httpx -tls-grab` | `<target>-live.json`, count = records with a `tls` field |
| `6 triage` | `parse_httpx.py` (or `inline-fallback`) | the six list files, count = live URLs |
| `7 interesting review` | `manual` | `<target>-probe-review.md`, count = items flagged |
| `7 cname review` | `manual` | `<target>-probe-review.md`, count = third-party CNAMEs |
| `7 tls review` | `manual` | `<target>-probe-review.md`, count = certificate issues |
| `8 hand-off` | `operator` | `<target>-live.json`, `<target>-live-clean.txt` |
| `9 ledger check` | `ledger.py` | count = failed + not-performed entries |

### 1. Confirm inputs and scope

Fix `<target>`, `<subs>`, `<outdir>` and `<project>`. Stop only when no target was given or the target is not authorized / not in scope. Create the output folder: `mkdir -p "<outdir>"` / `New-Item -ItemType Directory -Force "<outdir>" | Out-Null`.

Every host in `<subs>` must be in scope for the program. A host whose scope is not confirmed is left out of the probe and logged (`--step "1 inputs and scope" --status not-performed --reason "scope not confirmed for <host>"`); the run continues with the remaining hosts. When `<subs>` does not exist, log steps 3 to 7 as not-performed with reason "no subdomain list at <subs>", tell the user, and go to step 8.

### 2. Prerequisites and auto-install

Check:

```bash
python3 --version
"${HTTPX_BIN:-httpx}" -version 2>&1 | grep -i 'projectdiscovery\|current version'
```

```powershell
python --version
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
(& $httpx -version 2>&1 | Out-String) -match 'projectdiscovery|Current Version'
```

Python missing: run the Auto-install command for the OS from the Prerequisites table, re-run the check, and log `2 prerequisites python` as `done-after-install`, or `not-performed` with the install attempt.

httpx missing, erroring, or the Python client (no ProjectDiscovery banner): run the block below without asking. It tries `go install`, then the release binary, then installing Go; it sets `HTTPX_BIN` for the rest of the run.

bash (Linux/macOS, Git Bash):

```bash
TOOLS="$PWD/recon/<project>/.tools"; mkdir -p "$TOOLS"
is_pd() { [ -n "$1" ] && "$1" -version 2>&1 | grep -qi 'projectdiscovery\|current version'; }
try_go() { command -v go >/dev/null 2>&1 && go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest \
           && export HTTPX_BIN="$(go env GOPATH)/bin/httpx"; }
case "$(uname -s)" in Darwin) os=macos;; MINGW*|MSYS*|CYGWIN*) os=windows;; *) os=linux;; esac
case "$(uname -m)" in aarch64|arm64) arch=arm64;; i?86) arch=386;; *) arch=amd64;; esac

try_go                                                     # route A: go install
if ! is_pd "$HTTPX_BIN"; then                              # route B: release binary
  url=$(curl -fsSL https://api.github.com/repos/projectdiscovery/httpx/releases/latest \
        | grep -o '"browser_download_url": *"[^"]*"' | cut -d'"' -f4 | grep -i "_${os}_${arch}\.zip$" | head -1)
  curl -fsSL -o "$TOOLS/httpx.zip" "$url" \
    && { unzip -o -q "$TOOLS/httpx.zip" -d "$TOOLS" || python3 -m zipfile -e "$TOOLS/httpx.zip" "$TOOLS"; } \
    && chmod +x "$TOOLS"/httpx*
  export HTTPX_BIN="$TOOLS/httpx"; [ "$os" = windows ] && export HTTPX_BIN="$TOOLS/httpx.exe"
fi
if ! is_pd "$HTTPX_BIN"; then                              # route C: install Go, then go install
  if [ "$os" = macos ]; then brew install go
  else sudo -n apt-get install -y golang-go || sudo -n dnf install -y golang || sudo -n pacman -S --noconfirm go || {
         v=$(curl -fsSL 'https://go.dev/VERSION?m=text' | head -1); mkdir -p "$HOME/.local"
         curl -fsSL "https://go.dev/dl/$v.linux-$arch.tar.gz" | tar -C "$HOME/.local" -xz
         export PATH="$HOME/.local/go/bin:$PATH"; }
  fi
  try_go
fi
is_pd "$HTTPX_BIN" && "$HTTPX_BIN" -version                # re-check
```

PowerShell (Windows):

```powershell
$tools = Join-Path (Get-Location) 'recon\<project>\.tools'; New-Item -ItemType Directory -Force $tools | Out-Null
function Test-PdHttpx($bin) { try { [bool]((& $bin -version 2>&1 | Out-String) -match 'projectdiscovery|Current Version') } catch { $false } }
function Find-Go { $g = (Get-Command go -ErrorAction SilentlyContinue).Source
  if (-not $g -and (Test-Path "$env:ProgramFiles\Go\bin\go.exe")) { $g = "$env:ProgramFiles\Go\bin\go.exe" }; $g }
function Install-HttpxWithGo { $go = Find-Go; if ($go) { & $go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest
  $env:HTTPX_BIN = Join-Path (& $go env GOPATH) 'bin\httpx.exe' } }

Install-HttpxWithGo                                        # route A: go install
if (-not (Test-PdHttpx $env:HTTPX_BIN)) {                  # route B: release binary
  $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'amd64' }
  $rel = Invoke-RestMethod https://api.github.com/repos/projectdiscovery/httpx/releases/latest
  $asset = $rel.assets | Where-Object { $_.name -like "*_windows_$arch.zip" } | Select-Object -First 1
  Invoke-WebRequest $asset.browser_download_url -OutFile "$tools\httpx.zip" -UseBasicParsing
  Expand-Archive "$tools\httpx.zip" -DestinationPath $tools -Force
  $env:HTTPX_BIN = "$tools\httpx.exe"
}
if (-not (Test-PdHttpx $env:HTTPX_BIN)) {                  # route C: install Go, then go install
  winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements
  Install-HttpxWithGo
}
if (Test-PdHttpx $env:HTTPX_BIN) { & $env:HTTPX_BIN -version }   # re-check
```

Log `2 prerequisites httpx` as `done` (already present), `done-after-install` (with `--install "<route> -> ok"`), or `not-performed` with every route tried in `--install`. When httpx still cannot run: send the NOT PERFORMED line, log `5 probe`, `5 cname`, `5 tls-grab`, `4 asn enrichment`, `6 triage` and the three step 7 entries as not-performed with reason "httpx not installed", and continue at step 8.

### 3. Build the probe input

Always probe from a cleaned copy (trimmed, de-duplicated, no blank lines, no BOM, LF endings):

```bash
tr -d '\r' < "<subs>" | LC_ALL=C sed $'1s/^\xef\xbb\xbf//' | awk '{$1=$1; if ($0 != "") print}' | sort -u > "<outdir>/<target>-probe-input.txt"
grep -c . "<outdir>/<target>-probe-input.txt"
```

```powershell
Get-Content "<subs>" | ForEach-Object { $_.Trim() } | Where-Object { $_ } | Sort-Object -Unique | Set-Content -Encoding ascii "<outdir>/<target>-probe-input.txt"
@(Get-Content "<outdir>/<target>-probe-input.txt").Count
```

Windows PowerShell 5.1 writes a BOM with `-Encoding utf8`, and httpx would then read the first hostname with a BOM prefix; that is why the list is written as ASCII. Drop the hosts removed in step 1 from this file. The count is `<N>` for step 6.

When the count is 0: log `3 probe input` as `done` with `--count 0`, log steps 4 to 7 as not-performed with reason "input list has 0 hosts", tell the user, and go to step 8.

### 4. ASN enrichment (`-asn`)

`-asn` adds the owning ASN of each host (clusters hosts by network). httpx does the lookup through ProjectDiscovery's cloud API, which needs `PDCP_API_KEY` in the environment.

```bash
ASN_FLAG=""; [ -n "$PDCP_API_KEY" ] && ASN_FLAG="-asn"
```

```powershell
$asn = @(); if ($env:PDCP_API_KEY) { $asn = @('-asn') }
```

- Key set: `-asn` is in the step 5 command. After step 5 log `4 asn enrichment` as `done` with the number of records that carry an `asn` field (`grep -c '"asn"' "<outdir>/<target>-live.json"`). When the records exist but none has an `asn` field, or httpx reported an ASN/API-key error, log it as `failed` with httpx's message. When that error left `<target>-live.json` empty or absent, re-run step 5 once without `-asn`.
- Key not set: log `4 asn enrichment` as `not-performed` with reason "PDCP_API_KEY not set", send `NOT PERFORMED: subdomain-prober / 4 asn enrichment / httpx -asn: PDCP_API_KEY not set; install tried: none (API key) -> n/a` and tell the user how to get the key (Prerequisites table). Step 5 runs without `-asn`.

### 5. Probe with httpx (JSON, multi-port, CNAME + TLS, resumable)

bash (Linux/macOS):

```bash
"${HTTPX_BIN:-httpx}" -l "<outdir>/<target>-probe-input.txt" -ports 80,443,8080,8443,4443,8888 \
  -ip $ASN_FLAG -cname -tls-grab -server -title -td -location -sc -cl \
  -follow-redirects -random-agent \
  -json -o "<outdir>/<target>-live.json" \
  -silent -t 50 -rl 150
```

PowerShell (Windows):

```powershell
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
& $httpx -l "<outdir>/<target>-probe-input.txt" -ports 80,443,8080,8443,4443,8888 `
  -ip @asn -cname -tls-grab -server -title -td -location -sc -cl `
  -follow-redirects -random-agent `
  -json -o "<outdir>/<target>-live.json" `
  -silent -t 50 -rl 150
```

`-cname` and `-tls-grab` are always in the command. Output: `<outdir>/<target>-live.json`, one JSON object per responding URL, including `cname` and `tls` fields (asm-report uses these for its subdomain-takeover, vendor/CNAME and TLS sections).

Resuming: when a scan was interrupted, re-run the exact same command with `-resume` added, from the same working directory; httpx continues from the `resume.cfg` it wrote there.

Ledger after the run (three entries, plus the step 4 entry):

```bash
J="<outdir>/<target>-live.json"
python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill subdomain-prober --target <target> \
  --step "5 probe" --tool httpx --status done --outputs "$J" --count "$(grep -c . "$J")"
python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill subdomain-prober --target <target> \
  --step "5 cname" --tool "httpx -cname" --status done --outputs "$J" --count "$(grep -c '"cname"' "$J")"
python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill subdomain-prober --target <target> \
  --step "5 tls-grab" --tool "httpx -tls-grab" --status done --outputs "$J" --count "$(grep -c '"tls"' "$J")"
```

PowerShell counts: `@(Get-Content $J | Where-Object { $_.Trim() }).Count`, `@(Select-String -Path $J -SimpleMatch '"cname"').Count`, `@(Select-String -Path $J -SimpleMatch '"tls"').Count`.

No host answered: httpx may write an empty file or none; create an empty `<target>-live.json` and log the three entries as `done` with `--count 0`. httpx errored (non-zero exit, crash): log `5 probe` as `failed` with the error text, send the NOT PERFORMED line, and continue with whatever JSON was written.

Flag reference:
- `-l` input list
- `-ports` probe these web ports (including non-default ones) instead of only 80/443
- `-ip` resolved IP address
- `-asn` owning ASN (clusters hosts by network; step 4)
- `-cname` CNAME record(s) of the host (takeover candidates, hosting/SaaS vendor)
- `-tls-grab` TLS certificate data (subject/issuer, SANs, expiry) in the `tls` field
- `-server` web server header
- `-title` page title
- `-td` technology detection (Wappalyzer-based)
- `-location` redirect `Location` header
- `-sc` HTTP status code
- `-cl` content length
- `-follow-redirects` follow redirects to the final page
- `-random-agent` random User-Agent (lighter WAF footprint)
- `-json` JSON-lines output; `-o` output file
- `-t` threads; `-rl` max requests per second; `-silent` results only
- `-resume` resume an interrupted scan from `resume.cfg`

Respect the program's rate-limit rules: lower `-rl` / `-t` when the program sets a limit below these values.

### 6. Triage the results (`scripts/parse_httpx.py`)

Primary:

```bash
python3 <skill-dir>/scripts/parse_httpx.py "<outdir>/<target>-live.json" --target <target> --input-count <N>
```

`<N>` is the count from step 3; `--outdir` defaults to the JSON file's folder. The script uses only the Python standard library, reads the JSON with or without a BOM, writes UTF-8 without BOM and LF line endings, ignores malformed lines, and makes no network requests. It writes the files listed under Output and prints the report. Log `6 triage` with `--tool parse_httpx.py`, the six list files in `--outputs` and the live URL count.

Fallback, used only when Python is missing and its auto-install in step 2 failed. It writes the same file names; in the bash form hostname keywords are matched without excluding the apex labels and the interesting lines carry no status or title. Log `6 triage` with `--tool inline-fallback --status done --reason "python not installed; inline fallback used"` and tell the user.

bash:

```bash
J="<outdir>/<target>-live.json"; P="<outdir>/<target>"; export LC_ALL=C
KW='admin|staging|stage|dev|debug|test|uat|internal|api|login|signin|sso|auth|dashboard|panel|console|jenkins|grafana|kibana'
urls() { grep -o '"url":"[^"]*"' | cut -d'"' -f4 | sort -u; }
urls < "$J" > "$P-live.txt"
grep -E '"status_code":200[,}]' "$J" | urls > "$P-200.txt"
grep -E '"status_code":30[12378][,}]|"chain_status_codes":\[30[12378][],]' "$J" | urls > "$P-redirects.txt"
grep -E '"status_code":40[13][,}]' "$J" | urls > "$P-auth-required.txt"
awk -F/ '{h=$3; sub(/:.*/,"",h); s=($1=="https:")?0:1; p=($3 ~ /:[0-9]+$/ && $3 !~ /:(80|443)$/)?1:0; print s p, h, $0}' "$P-live.txt" \
  | sort -k2,2 -k1,1 -k3,3 | awk '!seen[$2]++ {print $3}' | sort > "$P-live-clean.txt"
{ grep -iE "\"title\":\"[^\"]*($KW)|\"url\":\"https?://([^/\"]*[.0-9-])?($KW)[.0-9-]" "$J" | urls | sed 's/$/ [keyword]/'
  grep -E '^https?://[^/]*:[0-9]+' "$P-live.txt" | grep -vE '^https?://[^/]*:(80|443)(/|$)' | sed 's/$/ [non-default port]/'
} | sort -u > "$P-interesting.txt"
wc -l "$P-live.txt" "$P-live-clean.txt" "$P-200.txt" "$P-redirects.txt" "$P-auth-required.txt" "$P-interesting.txt"
```

PowerShell:

```powershell
$dir = (Resolve-Path "<outdir>").Path; $J = Join-Path $dir "<target>-live.json"; $P = Join-Path $dir "<target>"
$kw = 'admin|staging|stage|dev|debug|test|uat|internal|api|login|signin|sso|auth|dashboard|panel|console|jenkins|grafana|kibana'
$recs = @(Get-Content $J -Encoding UTF8 | Where-Object { $_.Trim() } | ForEach-Object { try { $_ | ConvertFrom-Json } catch {} } | Where-Object { $_.url -and -not $_.failed })
function Save-List($name, $items) { $i = @($items | Where-Object { $_ } | Sort-Object -Unique)
  $text = if ($i.Count) { ($i -join "`n") + "`n" } else { '' }
  [IO.File]::WriteAllText("$P-$name.txt", $text, (New-Object Text.UTF8Encoding $false)); "{0,6} {1}" -f $i.Count, "$P-$name.txt" }
$redir = 301,302,303,307,308
Save-List 'live' ($recs | ForEach-Object { $_.url })
Save-List '200' ($recs | Where-Object { $_.status_code -eq 200 } | ForEach-Object { $_.url })
Save-List 'redirects' ($recs | Where-Object { $redir -contains $_.status_code -or $redir -contains @($_.chain_status_codes)[0] } | ForEach-Object { $_.url })
Save-List 'auth-required' ($recs | Where-Object { 401,403 -contains $_.status_code } | ForEach-Object { $_.url })
Save-List 'live-clean' ($recs | Group-Object { ([uri]$_.url).Host.ToLower() } | ForEach-Object {
  ($_.Group | Sort-Object @{e={([uri]$_.url).Scheme -ne 'https'}}, @{e={80,443 -notcontains ([uri]$_.url).Port}}, url | Select-Object -First 1).url })
Save-List 'interesting' ($recs | ForEach-Object { $u = [uri]$_.url; $r = @(); $l = $u.Host.ToLower().Split('.')
  $toks = @(); if ($l.Count -gt 2) { $toks = @($l[0..($l.Count-3)] | ForEach-Object { $_ -split '[-\d]+' } | Where-Object { $_ }) }
  if ("$($_.title)" -match $kw -or @($toks | Where-Object { $_ -match "^($kw)$" }).Count) { $r += 'keyword' }
  if (80,443 -notcontains $u.Port) { $r += "port $($u.Port)" }
  if ($r) { "$($_.url) - $($_.status_code) - $($_.title) [$($r -join ', ')]" } })
```

When `<target>-live.json` does not exist (httpx could not be installed), `6 triage` is logged not-performed with reason "no <target>-live.json".

### 7. Review the findings

Write the notes for all three passes to `<outdir>/<target>-probe-review.md` (one heading per pass; write "none found" under a heading with no items) and log one ledger entry per pass.

a. Interesting hosts (`7 interesting review`). Read `<outdir>/<target>-interesting.txt`. Each line is `URL - status - title [reasons]`. A host is flagged when:
- its title, or a hostname label left of the apex, contains admin, staging/stage, dev, debug, test, uat, internal, api, login/signin/sso/auth, dashboard, panel, console, jenkins, grafana or kibana
- it answered on a non-default port (8080, 8443, 4443, 8888, ...)

Also read `<target>-live.json` for development/debug indicators: stack traces in titles, framework debug pages, exposed technology versions from `tech`. List the items that deserve manual testing.

b. CNAMEs (`7 cname review`). From the `cname` fields list every host whose CNAME points at a third-party service (cloud storage, SaaS, CDN, hosting), with the CNAME target; these are the takeover candidates and the vendor map.

c. TLS certificates (`7 tls review`). From the `tls` fields list certificates that are expired, self-signed, or issued for other names than the host.

Report the flagged items to the user for manual review.

### 8. Hand off

Give the user or the calling skill: the step 6 summary report, the step 7 notes, the output file paths, and every NOT PERFORMED line sent during the run. subdomain-orchestrator continues from `<target>-live.json` and `<target>-live-clean.txt`; asm-report reads `<target>-live.json` later. Log `8 hand-off`.

### 9. Ledger check

List this run's entries and compare them with the entry table at the top of the Workflow section; every row must be present for `<target>`:

```bash
python3 -c "import json,sys; [print('|', e['step'], '|', e['tool'], '|', e['status'], '|', e['count'], '|', e['reason'] or '-', '|') for e in map(json.loads, open(sys.argv[1])) if e['skill'] == 'subdomain-prober' and e['target'] == sys.argv[2]]" recon/<project>/run-ledger.jsonl <target>
```

(The same line works in PowerShell with `python` or `py -3`. Without Python: `grep 'subdomain-prober | <target> |' recon/<project>/RUN-LOG.md` / `Select-String -Path recon/<project>/RUN-LOG.md -SimpleMatch 'subdomain-prober | <target> |'`.)

Write any entry that is absent now, with its true status. Then log `9 ledger check` with `--count` = the number of failed + not-performed entries, and report every failed / not-performed entry to the user.

### Ledger without Python

Used only when Python is missing and its auto-install failed. Append the same two lines by hand for every entry:

```bash
ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf '{"ts":"%s","skill":"subdomain-prober","target":"%s","step":"%s","technique":"%s","tool":"%s","status":"%s","reason":"%s","install_attempt":"%s","outputs":[],"count":null}\n' \
  "$ts" "<target>" "<step>" "<step>" "<tool>" "<status>" "<reason>" "<install>" >> recon/<project>/run-ledger.jsonl
printf -- '- %s [%s] subdomain-prober | %s | %s | %s | reason: %s\n' "$ts" "<status>" "<target>" "<step>" "<tool>" "<reason>" >> recon/<project>/RUN-LOG.md
```

```powershell
$ts = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$e = [ordered]@{ ts=$ts; skill='subdomain-prober'; target='<target>'; step='<step>'; technique='<step>'; tool='<tool>'; status='<status>'; reason='<reason>'; install_attempt='<install>'; outputs=@(); count=$null }
Add-Content -Encoding ascii recon/<project>/run-ledger.jsonl ($e | ConvertTo-Json -Compress)
Add-Content -Encoding ascii recon/<project>/RUN-LOG.md "- $ts [<status>] subdomain-prober | <target> | <step> | <tool> | reason: <reason>"
```

## Output

All files go to `<outdir>` (default `recon/<project>/subs/<apex>`); the names are what subdomain-orchestrator and asm-report expect, so do not rename them:
- `<target>-probe-input.txt` cleaned, de-duplicated probe input (step 3)
- `<target>-live.json` raw httpx JSON lines (status, title, tech, webserver, IP, ASN, `cname`, `tls`)
- `<target>-live.txt` every live URL, sorted and de-duplicated
- `<target>-live-clean.txt` one URL per hostname (prefers https, then a default port); good input for crawlers and screenshotters
- `<target>-200.txt` 200 OK responses
- `<target>-redirects.txt` 301/302/303/307/308 responses (because of `-follow-redirects`, `status_code` is the final page's code, so the script also counts a URL as a redirect when the first code in `chain_status_codes` is 3xx; such a URL can appear in both the 200 and redirect lists)
- `<target>-auth-required.txt` 401/403 responses
- `<target>-interesting.txt` hosts flagged for manual review
- `<target>-probe-review.md` notes from the three review passes of step 7

Project-level: `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md` (the run ledger), and `recon/<project>/.tools/` when a release binary was downloaded.

## Final report format

`parse_httpx.py` prints the first block; pass it on to the user with the notes from step 7, then add the "Performed / Not performed" table built from the ledger (step 9 command), one row per ledger entry of this run:

```
=== Probing Complete ===
Target: <target>
Input subdomains: <input_count>
Live webservers: <live_count> (unique hosts: <host_count>)

Breakdown:
  200 OK: <count>
  Redirects: <count>
  Auth Required: <count>
  Other: <count>
  Flagged for review: <count>

Output files:
  <outdir>/<target>-live.json
  <outdir>/<target>-live.txt
  ...

Performed / Not performed
| Step | Tool / technique | Status | Count | Reason / install attempt |
|---|---|---|---|---|
| 1 inputs and scope | operator | done | 0 | - |
| 2 prerequisites python | python | done | - | - |
| 2 prerequisites httpx | httpx | done-after-install | - | go install -> ok |
| 3 probe input | sort-dedupe | done | <N> | - |
| 4 asn enrichment | httpx -asn | not-performed | - | PDCP_API_KEY not set |
| 5 probe | httpx | done | <count> | - |
| 5 cname | httpx -cname | done | <count> | - |
| 5 tls-grab | httpx -tls-grab | done | <count> | - |
| 6 triage | parse_httpx.py | done | <count> | - |
| 7 interesting review | manual | done | <count> | - |
| 7 cname review | manual | done | <count> | - |
| 7 tls review | manual | done | <count> | - |
| 8 hand-off | operator | done | - | - |
| 9 ledger check | ledger.py | done | <count> | - |
```

The statuses above are an example; the table always shows what the ledger holds for this run, including every failed and not-performed row with its reason.

## Performance notes

- Without `-ports`, httpx tries https (443) and falls back to http (80); with `-ports` it probes every listed port, so expect roughly 6x the requests.
- `-tls-grab` adds a TLS handshake per https endpoint; it is cheap compared with the multi-port probing.
- `-t 50 -rl 150` is the default; large lists (10K+ hosts across 6 ports) can take tens of minutes.
- Always confirm you are running the ProjectDiscovery binary (`$HTTPX_BIN` or `httpx`), not the Python `httpx` command (see Prerequisites).
