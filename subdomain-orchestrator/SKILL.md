---
name: subdomain-orchestrator
description: >-
  Runs TBHM-style subdomain enumeration for each owned apex domain by coordinating the
  subdomain-passive, subdomain-brute, subdomain-permutations and subdomain-prober skills:
  passive collection, DNS brute force, pattern-based permutation, merge and dedupe (plus
  cert-recon hostnames), live-host probing with ProjectDiscovery httpx (with CNAME and TLS
  data), and a per-apex report under recon/<project>/subs/<apex>. Every phase runs on every
  apex; missing tools are auto-installed, and failures are logged to the run ledger while
  the run continues. Reads the consolidated apex list
  recon/<project>/apex/apexes-all-owned.txt and runs once per apex (step 4 of the recon
  funnel, before asm-report). Cross-platform (Linux, macOS, Windows). USE WHEN the user asks
  to enumerate all subdomains of a domain, run subdomain recon, run subdomain enumeration
  across every owned apex of a program, or chain passive + brute + permutations + httpx
  probing.
---

## Checklist

Run these in order for each apex; tick each one as you go.

- [ ] 1. Confirm target and scope: `<project>`, the apex list (default `recon/<project>/apex/apexes-all-owned.txt`, or the one `<apex>` given by the user), the wordlist path if the user gave one, and `<outdir>` (default `recon/<project>/subs/<apex>`, absolute path). An apex whose scope is not confirmed is logged not-performed and the run moves to the next apex
- [ ] 2. Prerequisite check and auto-install: the four phase skills, Python 3, Go, subfinder, dnsx, ProjectDiscovery httpx (`$HTTPX_BIN` or `httpx`), and the key env vars `GITHUB_TOKEN`, `GITLAB_TOKEN`, `PDCP_API_KEY` (see Prerequisites); one ledger entry each
- [ ] 3. Phase 1, passive: run subdomain-passive (every engine in its checklist), which writes `<outdir>/<apex>-passive-all.txt`
- [ ] 4. Phase 2a, brute force: run subdomain-brute with the given wordlist, or with no wordlist so that it downloads the SecLists DNS wordlist itself; it writes `<outdir>/<apex>-brute.txt`
- [ ] 5. Phase 2b, permutation seed: `merge_subs.py --inputs` the passive and brute files into `<outdir>/<apex>-perm-seed.txt`
- [ ] 6. Phase 2c, permutations: when the seed is non-empty, run subdomain-permutations on it; it writes `<outdir>/<apex>-permutations.txt`. Seed empty: log not-performed, reason "passive+brute set is empty"
- [ ] 7. Phase 3, merge: `merge_subs.py --inputs` the passive, brute and permutations files plus `recon/<project>/certs/cert-hostnames.txt` into `<outdir>/<apex>-all-subdomains.txt`; one ledger entry for the merge and one for the cert-hostnames input
- [ ] 8. Phase 4, probe: when the merge is non-empty, run subdomain-prober on the merged file with the httpx flags `-cname -tls-grab`; it writes `<outdir>/<apex>-live.json`, `<outdir>/<apex>-live.txt` and its triage lists. Merge empty: log not-performed, reason "merge found 0 hosts"
- [ ] 9. CNAME/TLS evidence check: confirm `<apex>-live.json` carries `cname` and `tls` fields; if not, re-run the probe once with the flags and log the result
- [ ] 10. Final report: build the Performed / Not performed table from the ledger with `ledger_report.py`, write `<outdir>/<apex>-enum-report.txt` (format below) and show it to the user
- [ ] 11. Repeat items 1-10 for the next apex; after the last one give the per-apex summary and hand `recon/<project>/` to asm-report
- [ ] 12. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every checklist item, phase, tool and input above is performed on every run, for every apex. There is one path; nothing is left out to save time.
- A step waits only on an objective input fact stated in the checklist (seed empty, merge empty, apex scope not confirmed). When that fact blocks it, it is logged `not-performed` with that reason.
- Missing or broken tool: run its Auto-install command from Prerequisites without asking, re-run the version check, then retry the step (status `done-after-install`).
- Still failing (install failed, key env var not set, service down, phase errored, phase skill not found): (a) write a ledger entry `failed` or `not-performed` with the concrete reason and the install attempt, (b) tell the user at once in one line: `NOT PERFORMED: subdomain-orchestrator / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`, (c) continue with the next phase and then the next apex. A failed phase never stops the run and is never a reason to drop a later phase.
- Ledger command (one entry per checklist item and one per tool/input inside it, per apex; `--step` starts with the item number):
  ```
  python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill subdomain-orchestrator \
      --target <apex> --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  (Windows: `py -3` or `python`; in PowerShell put the command on one line or use a backtick instead of `\`.) It appends to `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md`.
- `done` requires the output file to exist: pass `--outputs` and `--count`. A phase that ran and found nothing is `done` with `--count 0`, not a failure.
- Each phase skill writes its own ledger entries under its own `--skill` name with the same `--project-dir` and `--target <apex>`; this skill adds one entry per phase on top of them.
- Only two things stop the run: no target (no apex given and no apex list), or the target is not authorised / not in scope.

# subdomain-orchestrator

This skill does no enumeration itself. It runs the phase skills in order, passes the files between them, merges what they find and writes one report per apex. Every phase writes plain-text files with one hostname per line into that apex's `<outdir>`. `<skill-dir>` below means this skill's own folder (the one containing this SKILL.md); `<perm-skill-dir>` means the `subdomain-permutations` skill's folder. `python3` means `python3` on Linux/macOS and `python` or `py -3` on Windows.

## Place in the recon funnel

1. recon-acquisition-search (corporate entities bought + their domains)
2. apex-discovery (brand/TLD variants, registrar/WHOIS/DNS checks, and consolidation: merges every `recon/<project>/*/apexes-owned.txt` into `recon/<project>/apex/apexes-all-owned.txt`)
3. Pivots that find more apexes/IP space: reverse-whois-recon, cert-recon, asn-recon, recon-tenant-domains (re-run the apex-discovery merge after them)
4. **subdomain-orchestrator once per owned apex** (this skill; drives subdomain-passive, subdomain-brute, subdomain-permutations, subdomain-prober)
5. asm-report reads `recon/<project>/`

Phases for every apex, always in this order: passive, then brute force, then permutations (seeded from passive + brute), then merge (with cert-recon hostnames), then probe.

## Input

```
Project:     <project>           (folder under recon/; default: the target's slug, e.g. company name or root domain)
Apexes:      recon/<project>/apex/apexes-all-owned.txt   (default; one apex per line)
             or a single <apex> given by the user
Wordlist:    <path/to/dns-wordlist.txt>   (when the user gave one; otherwise subdomain-brute downloads the SecLists DNS wordlist itself)
Output dir:  <outdir>            (default: recon/<project>/subs/<apex>; an outdir the user gives always wins)
```

Only enumerate targets the user is authorised to test (bug-bounty scope or an engagement letter). `apexes-all-owned.txt` holds only apexes with verdict OWNED. Check each one against the program scope before phase 1: an apex that is clearly out of scope, or whose scope cannot be confirmed from what the user provided, is not enumerated. Log it (`--step "1 scope" --status not-performed --reason "scope not confirmed for <apex>"`), tell the user in one line, and go on with the next apex; do not wait for an answer. An apex that passes is logged `--step "1 scope" --status done`. LIKELY / PARKED / UNRELATED apexes are enumerated only when the user explicitly adds them.

Use an absolute path for `<outdir>`: some phase skills run their commands from their own folder, so a relative path would land inside the skill folder.

Do not ask for a wordlist. With no path given, pass `Wordlist: none given` to subdomain-brute; downloading the SecLists DNS wordlist is that skill's job and is described in its SKILL.md.

### One run per apex

Read the apex list (drop blank lines and `#` comments; the file may be LF or CRLF), then run items 1-10 for each apex with its own `<outdir>`:

```bash
# bash (Linux/macOS): list the apexes and create their folders
tr -d '\r' < "recon/<project>/apex/apexes-all-owned.txt" | grep -v '^[[:space:]]*#' | sed '/^[[:space:]]*$/d' | tr 'A-Z' 'a-z' | sort -u |
  while read -r apex; do mkdir -p "recon/<project>/subs/$apex"; echo "$apex"; done
```

```powershell
# PowerShell (Windows): list the apexes and create their folders
Get-Content "recon/<project>/apex/apexes-all-owned.txt" | ForEach-Object { $_.Trim().ToLower() } |
  Where-Object { $_ -and -not $_.StartsWith('#') } | Sort-Object -Unique | ForEach-Object {
    New-Item -ItemType Directory -Force "recon/<project>/subs/$_" | Out-Null; $_ }
```

If `apexes-all-owned.txt` is missing or empty and the user gave no apex, there is no target: stop and tell the user to run apex-discovery (its consolidation step) or to name the apexes. Apexes are independent. With a subagent tool, run up to three apexes at a time so rate limits and resolvers are not overloaded; without one, run them one after another. Either way every apex in the list is processed.

## Prerequisites

Run every check at the start (checklist item 2). On a failed check, run the Auto-install command for the current OS without asking, re-run the check, and log the result (`done`, `done-after-install`, or `not-performed` with `--install "<cmd> -> <result>"`). `sudo -n` never prompts: if it fails, that install attempt failed.

| Need | Check | Auto-install (per OS) | If it still fails |
|------|-------|-----------------------|-------------------|
| Phase skills `subdomain-passive`, `subdomain-brute`, `subdomain-permutations`, `subdomain-prober` | Each is in the available-skills list | Read the skill straight from the package: `<skill-dir>/../<name>/SKILL.md` (the phase skills ship next to this one), then `~/.claude/skills/<name>/SKILL.md`, and follow it in this session | Log not-performed with reason "skill <name> not found", tell the user, continue. Lost: that whole phase (passive names, brute names, permutation names, or live-host data). Do not improvise the phase. |
| Python 3.8+ | `python3 --version` (Windows: `python --version` or `py -3 --version`) | Windows `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements`; macOS `brew install python`; Linux `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3`, `sudo -n pacman -S --noconfirm python`) | Log not-performed, tell the user, continue. Merge with the shell fallback under Phase 3 and write the ledger lines by hand into `recon/<project>/RUN-LOG.md`. Lost: `merge_subs.py`, `ledger.py`, `ledger_report.py` and the phase skills' helper scripts. |
| Go (to install the tools below) | `go version` | Windows `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements`; macOS `brew install go`; Linux `sudo -n apt-get install -y golang-go` (or `sudo -n dnf install -y golang`), else the tarball: `v=$(curl -s 'https://go.dev/VERSION?m=text' \| head -1); mkdir -p "$HOME/.local"; curl -sL "https://go.dev/dl/$v.linux-amd64.tar.gz" \| tar -C "$HOME/.local" -xz; export PATH="$HOME/.local/go/bin:$PATH"` | Log not-performed, tell the user, continue. Install each tool from its release binary instead (block below). |
| subfinder (subdomain-passive) | `subfinder -version` | `go install -v github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest`, then call `$(go env GOPATH)/bin/subfinder`; else the release binary (block below, `tool=subfinder`) | Log not-performed, tell the user, continue. Lost: the largest passive source; subdomain-passive still runs its other engines. |
| dnsx (subdomain-brute, subdomain-permutations) | `dnsx -version` | `go install -v github.com/projectdiscovery/dnsx/cmd/dnsx@latest`; else the release binary (`tool=dnsx`). Set `DNSX_BIN` to the full path when it is not on PATH | Log not-performed, tell the user, continue. Lost: the brute-force phase and dnsx wildcard filtering; subdomain-permutations still runs on its built-in Python resolver. |
| httpx (ProjectDiscovery, **not** the Python `httpx` package) (subdomain-prober) | Use `$HTTPX_BIN` if set, else `httpx`. bash `"${HTTPX_BIN:-httpx}" -version`; PowerShell `$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }; & $httpx -version`. It must print a ProjectDiscovery banner/version | `go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest`, then set `HTTPX_BIN` to the Go binary (bash `export HTTPX_BIN="$(go env GOPATH)/bin/httpx"`, PowerShell `$env:HTTPX_BIN = "$(go env GOPATH)\bin\httpx.exe"`); this also fixes the Python package's `httpx` CLI shadowing it on PATH. Else the release binary (`tool=httpx`) | Log not-performed, tell the user, continue. Lost: the probe phase (live hosts, CNAME, TLS); that apex ends with `<apex>-all-subdomains.txt` and the report. |
| DNS wordlist | A path the user gave exists and is not empty | None here: with no usable path, subdomain-brute downloads the SecLists `Discovery/DNS` wordlist from https://github.com/danielmiessler/SecLists itself | subdomain-brute logs the download; here log phase 2a not-performed, tell the user, continue. Lost: brute-force names. |
| Public resolvers | `<outdir>/resolvers.txt` exists and is not empty after phase 2a | subdomain-brute downloads `resolvers.txt` from https://github.com/trickest/resolvers itself | Log not-performed, tell the user, continue. Brute and permutations fall back to built-in public resolvers (slower, less accurate). |
| API keys in env vars `GITHUB_TOKEN`, `GITLAB_TOKEN`, `PDCP_API_KEY` (plus keys in subfinder's `provider-config.yaml`) | bash `echo "${GITHUB_TOKEN:+set}"`, PowerShell `[bool]$env:GITHUB_TOKEN` (same for the others) | Cannot be installed. Tell the user where to get each: GitHub personal access token (no scopes) at https://github.com/settings/tokens; GitLab token with `read_api` at https://gitlab.com/-/user_settings/personal_access_tokens; free ProjectDiscovery key at https://cloud.projectdiscovery.io | Log not-performed with reason "<VAR> not set", tell the user, continue. Lost: GitHub code-search names, GitLab code-search names, chaos names and httpx `-asn` data respectively. The phase skills still attempt every other source. |

Keep keys in environment variables; never paste them into a command line, a ledger entry or a report.

Release-binary install (used when `go install` fails; ProjectDiscovery assets are named `<tool>_<version>_<os>_<arch>.zip`):

```bash
# bash (Linux/macOS)
tool=httpx; tools="recon/<project>/.tools"; mkdir -p "$tools"
os=$(uname -s | tr 'A-Z' 'a-z'); [ "$os" = darwin ] && os=macOS
arch=$(uname -m); case "$arch" in x86_64) arch=amd64;; aarch64|arm64) arch=arm64;; esac
url=$(curl -s "https://api.github.com/repos/projectdiscovery/$tool/releases/latest" | grep -o "https://[^\"]*_${os}_${arch}\.zip" | head -1)
curl -sL "$url" -o "$tools/$tool.zip" && unzip -o -q "$tools/$tool.zip" -d "$tools" && chmod +x "$tools/$tool" && "$tools/$tool" -version
```

```powershell
# PowerShell (Windows)
$tool = 'httpx'; $tools = "recon/<project>/.tools"; New-Item -ItemType Directory -Force $tools | Out-Null
$arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'amd64' }
$rel = Invoke-RestMethod "https://api.github.com/repos/projectdiscovery/$tool/releases/latest"
$asset = $rel.assets | Where-Object { $_.name -like "*_windows_$arch.zip" } | Select-Object -First 1
Invoke-WebRequest $asset.browser_download_url -OutFile "$tools/$tool.zip" -UseBasicParsing
Expand-Archive -Force "$tools/$tool.zip" $tools; & "$tools/$tool.exe" -version
```

Call a tool installed this way by its full path (for httpx and dnsx, set `HTTPX_BIN` / `DNSX_BIN` to it and pass that on to the phase skills).

The phase skills each document their own installs, engines and flags in full, and auto-install their other tools (github-subdomains, gitlab-subdomains, assetfinder, chaos, amass, alterx, dnsgen ...) themselves. This table covers what this skill needs to coordinate them.

**Files written from PowerShell.** Windows PowerShell 5.1 adds a BOM with `-Encoding utf8` (and writes UTF-16 with `>` / `Out-File` by default). Any list that a tool reads as input (dnsx, httpx, subfinder, the phase scripts) must be written with `-Encoding ascii`, or with `[IO.File]::WriteAllLines($path, $lines, (New-Object Text.UTF8Encoding($false)))`. `merge_subs.py` itself writes UTF-8 without BOM, LF line endings.

## Phase 1: Passive (checklist item 3)

Run **subdomain-passive** with:

```
Target: <apex>
Project: <project>
Output directory: <outdir>
```

It runs every passive engine in its checklist (subfinder, GitHub, GitLab, crt.sh, assetfinder, chaos, amass ...) and logs each one. Expected output: `<outdir>/<apex>-passive-all.txt` (plus per-engine files `<apex>-subfinder.txt`, `<apex>-crt.txt`, ...). Count the lines and log `--step "3 passive" --tool subdomain-passive --status done --outputs <file> --count <n>`. If the file is missing or the skill errored, log `failed` with the reason, send the NOT PERFORMED line, and go on to phase 2a.

## Phase 2a: Brute force (checklist item 4)

Run **subdomain-brute** with:

```
Target: <apex>
Project: <project>
Wordlist: <path/to/dns-wordlist.txt>     (or "none given": download the SecLists DNS wordlist as your skill describes, do not ask)
Output directory: <outdir>
```

Expected output: `<outdir>/<apex>-brute.txt` (plus `<outdir>/resolvers.txt`). Log `--step "4 brute"` with the line count. Brute force runs whatever phase 1 returned. If dnsx could not be installed or the phase errored, log it, send the NOT PERFORMED line, and go on to item 5.

## Phase 2b: Permutation seed (checklist item 5)

The permutation phase learns from everything known so far, so build its seed from the passive and the brute results:

```
python3 <skill-dir>/scripts/merge_subs.py --target <apex> --outdir "<outdir>" --inputs "<outdir>/<apex>-passive-all.txt" "<outdir>/<apex>-brute.txt" --output "<outdir>/<apex>-perm-seed.txt"
```

It prints the count per file and the total, lists an input that does not exist as `missing`, and exits non-zero when the seed is empty. Log `--step "5 perm-seed" --tool merge_subs.py --status done --outputs <seed> --count <total>` (count 0 is still `done`).

## Phase 2c: Permutations (checklist item 6)

Condition: the seed has at least one host. With an empty seed, log `--step "6 permutations" --tool subdomain-permutations --status not-performed --reason "passive+brute set is empty"`, send the NOT PERFORMED line, and go on to phase 3.

Otherwise run **subdomain-permutations**. It learns the naming scheme of the known hosts (numeric series, env words like dev/stage/uat, regions, separators) and resolves the hosts it implies. Pass it this input block (its "Orchestrator mode"):

```
Target: <apex>
Project: <project>
Input subdomains: <outdir>/<apex>-perm-seed.txt
Output directory: <outdir>
```

whose core command is:

```
python3 <perm-skill-dir>/scripts/subperm.py "<outdir>/<apex>-perm-seed.txt" --domain <apex> --out "<outdir>" --pipeline-names --resolvers "<outdir>/resolvers.txt"
```

Pass `--resolvers` when `<outdir>/resolvers.txt` exists and is not empty; when phase 2a left none, leave the flag off and the script uses its built-in resolvers. The subdomain-permutations SKILL.md is authoritative for every other step and generator it runs.

Expected output: `<outdir>/<apex>-permutations.txt` (resolved permutations that were not already known; this is the file the merge reads), `<apex>-new-from-permutations.txt` (same list), `<apex>-permutations-raw.txt` (every generated candidate, before resolution), plus its working files `candidates.txt`, `resolved.txt`, `resolved.json`, `analysis.json` and `report.md` in `<outdir>`. Log `--step "6 permutations"` with the line count of `<apex>-permutations.txt`.

## Phase 3: Merge (checklist item 7)

Portable (any OS, Python 3 stdlib only). Always pass all four inputs; the fourth is `recon/<project>/certs/cert-hostnames.txt`, written by cert-recon for the whole project:

```
python3 <skill-dir>/scripts/merge_subs.py --target <apex> --outdir "<outdir>" --inputs "<outdir>/<apex>-passive-all.txt" "<outdir>/<apex>-brute.txt" "<outdir>/<apex>-permutations.txt" "recon/<project>/certs/cert-hostnames.txt"
```

The script:
- reads the files given with `--inputs`; one that does not exist is listed as `missing` and the rest are still merged; UTF-8 with or without BOM and UTF-16 input are all accepted
- lowercases each name and strips schemes, ports, paths, trailing dots, `*.` wildcards and extra columns (e.g. dnsx `[A] [ip]` output)
- keeps only `<apex>` and its subdomains, so the project-wide `cert-hostnames.txt` contributes just the hosts of this apex
- writes `<outdir>/<apex>-all-subdomains.txt` (or `--output <file>`) and prints the count for each file plus the total unique count (add `--json` for machine-readable output)

It exits with a non-zero code if nothing was merged (the output file is then empty).

Ledger entries for this item:
- `--step "7 merge" --tool merge_subs.py --status done --outputs "<outdir>/<apex>-all-subdomains.txt" --count <total unique>`
- `--step "7 merge cert-hostnames" --tool cert-hostnames.txt --status done --count <its per-file count>` when the file exists, or `--status not-performed --reason "recon/<project>/certs/cert-hostnames.txt does not exist (cert-recon has not written it)"` plus the NOT PERFORMED line when it does not.

Fallback when Python could not be installed (same result; record `shell-merge` as the tool):

```bash
# bash (Linux/macOS)
cat "<outdir>"/<apex>-{passive-all,brute,permutations}.txt "recon/<project>/certs/cert-hostnames.txt" 2>/dev/null | tr -d '\r' | tr 'A-Z' 'a-z' |
  sed 's/^\*\.//; s/\.$//' | awk -v a="<apex>" '$0==a || (length($0)>length(a) && substr($0,length($0)-length(a))=="."a)' | sort -u > "<outdir>/<apex>-all-subdomains.txt"
```

```powershell
# PowerShell (Windows); -Encoding ascii so httpx does not read a BOM
$apex = '<apex>'
Get-Content "<outdir>/$apex-passive-all.txt","<outdir>/$apex-brute.txt","<outdir>/$apex-permutations.txt","recon/<project>/certs/cert-hostnames.txt" -ErrorAction SilentlyContinue |
  ForEach-Object { $_.Trim().ToLower().TrimEnd('.') -replace '^\*\.','' } | Where-Object { $_ -eq $apex -or $_.EndsWith(".$apex") } | Sort-Object -Unique |
  Set-Content -Encoding ascii "<outdir>/$apex-all-subdomains.txt"
```

## Phase 4: Probe (checklist items 8 and 9)

Condition: `<apex>-all-subdomains.txt` has at least one host. With an empty merge, log `--step "8 probe" --tool subdomain-prober --status not-performed --reason "merge found 0 hosts"`, send the NOT PERFORMED line, and go to the final report.

Otherwise run **subdomain-prober** with:

```
Target: <apex>
Project: <project>
Input subdomains: <outdir>/<apex>-all-subdomains.txt
Output directory: <outdir>
Extra httpx flags: -cname -tls-grab   (required: asm-report needs CNAME and TLS data for takeover and certificate findings)
```

Tell the prober explicitly to keep `-cname -tls-grab` in its httpx command, so its probe looks like this:

```bash
# bash
"${HTTPX_BIN:-httpx}" -l "<outdir>/<apex>-all-subdomains.txt" -ports 80,443,8080,8443,4443,8888 \
  -ip -asn -cname -tls-grab -server -title -td -location -sc -cl \
  -follow-redirects -random-agent -json -o "<outdir>/<apex>-live.json" -silent -t 50 -rl 150
```

```powershell
# PowerShell
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
& $httpx -l "<outdir>/<apex>-all-subdomains.txt" -ports 80,443,8080,8443,4443,8888 `
  -ip -asn -cname -tls-grab -server -title -td -location -sc -cl `
  -follow-redirects -random-agent -json -o "<outdir>/<apex>-live.json" -silent -t 50 -rl 150
```

`-asn` is always attempted. If httpx errors on it or asks for a ProjectDiscovery key and `PDCP_API_KEY` is not set, the probe is re-run without `-asn` only (keep `-cname -tls-grab`), and the ASN lookup is logged not-performed with reason "PDCP_API_KEY not set" plus the NOT PERFORMED line.

Expected output: `<outdir>/<apex>-live.json` (raw httpx JSON lines with status, title, tech, IP, ASN, CNAME and TLS), `<outdir>/<apex>-live.txt` (every live URL), and its triage lists `<apex>-live-clean.txt`, `<apex>-200.txt`, `<apex>-redirects.txt`, `<apex>-auth-required.txt` and `<apex>-interesting.txt`. Log `--step "8 probe" --tool subdomain-prober --status done --outputs "<outdir>/<apex>-live.json" "<outdir>/<apex>-live.txt" --count <live URLs>`. Use the prober's summary and `<apex>-interesting.txt` for the "High-value targets" section of the report. If httpx is interrupted, subdomain-prober explains how to resume with `-resume`. If httpx could not be installed or the probe errored, log it, send the NOT PERFORMED line, and go to the final report.

**Item 9, CNAME/TLS evidence check.** Count the lines of `<apex>-live.json` that carry the `"tls"` key, and the same for `"cname"` (bash `grep -c '"tls"' "<outdir>/<apex>-live.json"`; PowerShell `(Select-String -Path "<outdir>/<apex>-live.json" -Pattern '"tls"').Count`). `tls` on no line at all means the flags were dropped: re-run the probe once with them. Log `--step "9 cname-tls check" --tool httpx --status done --count <lines with tls>`, or `failed` with reason "live.json has no cname/tls fields after re-run; takeover/TLS evidence missing" and the NOT PERFORMED line. With no `live.json` (item 8 not performed), log this item not-performed with the same reason as item 8.

## Running the phases

Each phase is a separate skill. Pass each one the apex (as `Target:`), the project, its input file paths and `<outdir>`, and tell it to write its ledger entries with `--project-dir recon/<project> --target <apex>`.

- **With a subagent tool (Agent/Task)**: start a general-purpose subagent for each phase and tell it to "use the `<skill-name>` skill" with the input block above, to perform every item of that skill's checklist, and never to stop to ask a question. Wait for each phase before starting the next (the permutation seed needs the brute output). Coordination needs reasoning, so the orchestrating session should use a capable model; the phase subagents mostly run tools, so a smaller, faster model is usually enough.
- **Without subagents**: invoke each skill in turn in this session. Run long commands in the background when the shell allows it.

Pseudocode:

```
for apex in read_lines("recon/<project>/apex/apexes-all-owned.txt"):   # or the single apex given
    if scope not confirmed for apex: ledger not-performed; continue
    outdir   = abspath("recon/<project>/subs/" + apex)                   # unless the user gave an outdir
    passive  = run_skill("subdomain-passive", apex, outdir)                              # failure: ledger + message, continue
    brute    = run_skill("subdomain-brute", apex, wordlist or "none given", outdir)      # failure: ledger + message, continue
    seed     = merge_subs.py --target apex --outdir outdir --inputs passive brute --output outdir/<apex>-perm-seed.txt
    if seed > 0: perm = run_skill("subdomain-permutations", seed, apex, outdir)
    else:        ledger not-performed "passive+brute set is empty"
    merge    = merge_subs.py --target apex --outdir outdir --inputs passive brute perm recon/<project>/certs/cert-hostnames.txt
    if merge > 0: probe = run_skill("subdomain-prober", apex, outdir/<apex>-all-subdomains.txt, outdir,
                                    extra_httpx_flags="-cname -tls-grab"); check cname/tls fields
    else:         ledger not-performed "merge found 0 hosts"
    write report (with the ledger table) to outdir/<apex>-enum-report.txt
then: per-apex summary, ledger check, hand recon/<project>/ to asm-report
```

## Error handling

- A phase that fails, or whose tool or skill could not be installed, gets a ledger entry and a NOT PERFORMED line; the next phase runs on whatever files exist, and the next apex is always processed. Partial results are still useful.
- If the merge produces 0 hosts, the probe is logged not-performed and the report says nothing was found for that apex; continue with the next apex.
- Do not re-run a phase that finished. If you have to re-run, keep the existing output files.

## Final report (checklist items 10-12)

The Performed / Not performed table comes from the ledger, never from memory. This command aggregates the ledger entries of this skill and of the four phase skills (subdomain-passive, subdomain-brute, subdomain-permutations, subdomain-prober) for that apex:

```
python3 <skill-dir>/scripts/ledger_report.py --project-dir recon/<project> --target <apex>
```

It prints one row per skill / step / tool with status, count, reason and install attempt (latest entry per step and tool; `--all` shows every entry; `--append <file>` also appends the table to a file), and adds a `not-performed` row for any of the five skills that has no entry for this apex. Such a row means a phase left no audit trail: log it for that phase and tell the user.

Write one report per apex to `<outdir>/<apex>-enum-report.txt` and print it:

```
=== Subdomain enumeration complete ===
Project:  <project>
Apex:     <apex>
Duration: <hh:mm:ss>

Phase results:
  Passive:        <n> subdomains   (or "failed: <reason>")
  Brute:          <n> subdomains   (or "not performed: <reason>")
  Permutations:   <n> subdomains   (or "not performed: <reason>")
  Cert hostnames: <n> in-scope hosts from certs/cert-hostnames.txt   (or "not performed: file does not exist")

Total unique: <n> subdomains
Live hosts:   <n> web servers   (CNAME/TLS data: yes | no)

Failed / not-performed: <every such row as "skill / step / tool: reason", or "none">

Output files:
  <outdir>/<apex>-all-subdomains.txt
  <outdir>/<apex>-live.txt
  <outdir>/<apex>-live.json
  recon/<project>/run-ledger.jsonl, recon/<project>/RUN-LOG.md

High-value targets:
  <admin/dev/staging/internal hosts, unusual ports, interesting titles or tech, as flagged by subdomain-prober>

Performed / Not performed (appended by ledger_report.py --append, every row, unedited):
| Skill | Step | Tool / technique | Status | Count | Reason | Install attempt |
|---|---|---|---|---|---|---|
| subdomain-orchestrator | 3 passive | subdomain-passive | done | <n> | - | - |
| subdomain-passive | <N> subfinder | subfinder | done-after-install | <n> | - | go install ... -> ok |
| subdomain-passive | <N> chaos | chaos | not-performed | - | PDCP_API_KEY not set | - |
| ... one row per tool and technique of all five skills ...
```

Order: write the report text to the file, log `--step "10 report" --tool ledger_report.py --status done --outputs "<outdir>/<apex>-enum-report.txt"`, then run `ledger_report.py --project-dir recon/<project> --target <apex> --append "<outdir>/<apex>-enum-report.txt"` so the table is the last section of the file and includes the item 10 row. Print the whole file to the user.

**Item 11.** After the last apex, give the user a one-line-per-apex summary (apex, total unique, live hosts, number of failed / not-performed entries; an apex left out for scope is listed with that reason) and point them to asm-report for `recon/<project>/`. Log `--step "11 summary"` once per run with `--target <project>`.

**Item 12, ledger check.** For each apex, confirm the table has an entry for every checklist item 1-10 of this skill and at least one entry from each of the four phase skills; add any entry that is missing. Then list every `failed` and `not-performed` entry of the run to the user in one block (skill / apex / step / tool: reason; install tried), even when each was already announced when it happened. Log `--step "12 ledger check"` once per run with `--target <project>` and `--count <number of failed + not-performed entries>`.
