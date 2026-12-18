---
name: subdomain-passive
description: Passive subdomain enumeration agent (cross-platform - Linux, macOS, Windows). USE WHEN collecting subdomains of an in-scope apex domain from passive sources without touching the target. Runs seven mandatory engines on every run - subfinder (engine 1, all sources), certificate transparency (crt.sh), GitHub/GitLab code search (github-subdomains, gitlab-subdomains), ProjectDiscovery chaos, assetfinder, amass passive. Missing tools are auto-installed; an engine that still cannot run (install failed, API key not set, source down) is written to the run ledger as not-performed, reported to the user, and the run continues. Merges and normalises the results and reports each engine's unique contribution. Phase 1 of subdomain-orchestrator (stage 4 of the recon funnel); writes to recon/<project>/subs/<apex> by default.
---

## Checklist

Operations this skill performs, in order:

- [ ] 1. Confirm the target apex domain is given and in scope
- [ ] 2. Prerequisites + auto-install: run `python scripts/check_tools.py`; auto-install every `[MISSING TOOL]` (Go first when it is missing), re-run the check; note every `[KEY NOT SET]`
- [ ] 3. Create `<outdir>` (default `recon/<project>/subs/<target>`, or the directory subdomain-orchestrator or the user passes)
- [ ] 4. Run subfinder, engine 1, all sources (`subfinder -d <target> -all -silent`) -> `<outdir>/<target>-subfinder.txt`
- [ ] 5. Query crt.sh with `python scripts/crtsh.py` -> `<target>-crt.txt`
- [ ] 6. Run github-subdomains (needs `GITHUB_TOKEN`, read from the environment, no `-t`) -> `<target>-github.txt`
- [ ] 7. Run gitlab-subdomains (needs `GITLAB_TOKEN`, read from the environment, no `-t`) -> `<target>-gitlab.txt`
- [ ] 8. Run chaos (needs `PDCP_API_KEY`) -> `<target>-chaos.txt`
- [ ] 9. Run assetfinder -> `<target>-assetfinder.txt`
- [ ] 10. Run amass passive -> `<target>-amass.txt`
- [ ] 11. Merge and normalise with `python scripts/merge_passive.py <target> <outdir>` -> `<target>-passive-all.txt` plus per-engine unique counts
- [ ] 12. Print the final report (per-engine counts, Performed / Not performed table, merged total, output path)
- [ ] 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every checklist step and every one of the seven engines is performed on every run. There is no reduced mode and no engine is left out by choice.
- Missing or broken tool -> auto-install it without asking (commands in Prerequisites) -> re-run its version check -> run the step. Log that as `done-after-install`.
- Still failing (install failed, key env var not set, source down, step errored) -> the run DOES NOT STOP: (a) write a ledger entry `not-performed` or `failed` with the concrete reason and the install attempt, (b) tell the user at once in one line: `NOT PERFORMED: subdomain-passive / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`, (c) continue with the next step.
- Missing API key: reason is `<VAR> not set`; tell the user how to get the key (Prerequisites table); continue.
- Ledger: one entry per checklist step, and each engine (subfinder, crt.sh, github-subdomains, gitlab-subdomains, chaos, assetfinder, amass) gets its own entry, per target. `--step` starts with the checklist number. `done` requires the output file to exist (pass `--outputs` and `--count`); an engine that ran and found nothing is `done` with `--count 0`.
  ```
  python scripts/ledger.py --project-dir recon/<project> --skill subdomain-passive --target <target> --step "<N> <short name>" --tool <tool> --status done|done-after-install|failed|not-performed [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  It appends to `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md`.
- Only two things stop this skill: no target given, or the target is not authorized / not in scope.

# subdomain-passive

Passive subdomain collection (TBHM methodology): gather names from third-party data sources only. No DNS resolution, brute force or probing of the target happens here; hand `<target>-passive-all.txt` to a resolver/prober skill afterwards.

Place in the recon funnel: stage 4. subdomain-orchestrator runs once per owned apex (from `recon/<project>/apex/apexes-all-owned.txt`) and drives this skill as its phase 1, followed by subdomain-brute, subdomain-permutations and subdomain-prober. It can also be run standalone on a single apex.

## Input

```
Target: <target>          (one owned apex domain)
Project: <project>        (default: slug of the target organisation or root domain)
Output directory: <outdir> (default: recon/<project>/subs/<target>)
```

When called by subdomain-orchestrator, use the `<outdir>` it passes. Standalone, default to `recon/<project>/subs/<target>`; an explicit user-supplied output directory always wins. All commands below are run from this skill's folder (so `scripts/...` resolves); resolve `<outdir>` and `recon/<project>` to absolute paths first (the default `recon/<project>/...` is relative to the user's working directory, not the skill folder) so output and the ledger do not land inside the skill folder, and quote them if they contain spaces. Replace `<target>`, `<project>` and `<outdir>` with real values. Commands without a shell-specific label work the same in bash, zsh and PowerShell. On Linux/macOS where only `python3` exists, substitute `python3` for `python`; on Windows `py -3` also works.

## Prerequisites

Everything in this table is mandatory. `python scripts/check_tools.py` prints `[MISSING TOOL]` (with the auto-install command) or `[KEY NOT SET]` for each row and looks in PATH, the Go bin folder, `~/.local/bin` and any `--tools-dir` (pass `--tools-dir recon/<project>/.tools`).

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3.8+ (crt.sh, merge, ledger) | `python --version` (or `python3`, `py -3`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements`; macOS: `brew install python`; Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`) | Log not-performed with reason, tell the user, continue. Lost: crt.sh names and the script merge. Merge with the shell fallback in step 11 and append the ledger lines to `recon/<project>/RUN-LOG.md` by hand |
| Go (to install the engines) | `go version` | Windows: `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements` (fallback `scoop install go` / `choco install golang -y`); macOS: `brew install go`; Linux: `sudo -n apt-get install -y golang-go`, fallback tarball: `mkdir -p ~/.local && curl -sSL "https://go.dev/dl/$(curl -sSL 'https://go.dev/VERSION?m=text' \| head -n1).linux-amd64.tar.gz" \| tar -xz -C ~/.local` then use `~/.local/go/bin/go` | Log not-performed with reason, tell the user, continue. Use the release-binary fallback for subfinder, chaos and amass; engines with no binary obtained are lost |
| subfinder (engine 1) | `subfinder -version` | Any OS: `go install -v github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest`. Fallback: release binary for the OS/arch from `https://github.com/projectdiscovery/subfinder/releases/latest` (`subfinder_<ver>_<windows\|linux\|macOS>_<amd64\|arm64>.zip`), unzip into `recon/<project>/.tools/`, call by full path. macOS also: `brew install subfinder` | Log not-performed with reason, tell the user loudly, continue. Lost: the biggest single source (50+ providers) |
| subfinder provider keys | `subfinder -ls` (lists sources) | Not installable: add keys (Shodan, Censys, SecurityTrails, VirusTotal, etc.) to `provider-config.yaml` (Linux/macOS `~/.config/subfinder/`, Windows `%USERPROFILE%\.config\subfinder\`) | subfinder still runs with the free sources; state the reduced coverage in the report and tell the user that provider keys increase it |
| github-subdomains | `github-subdomains -h` | Any OS: `go install -v github.com/gwen001/github-subdomains@latest` | Log not-performed with reason, tell the user, continue. Lost: names leaked in GitHub code |
| `GITHUB_TOKEN` | `python scripts/check_tools.py` | Not installable: GitHub personal access token (no scopes needed), https://github.com/settings/tokens | Log step 6 not-performed "GITHUB_TOKEN not set", tell the user how to get it, continue. Lost: GitHub code-search names |
| gitlab-subdomains | `gitlab-subdomains -h` | Any OS: `go install -v github.com/gwen001/gitlab-subdomains@latest` | Log not-performed with reason, tell the user, continue. Lost: names leaked in GitLab code |
| `GITLAB_TOKEN` | `python scripts/check_tools.py` | Not installable: GitLab personal access token with `read_api`, https://gitlab.com/-/user_settings/personal_access_tokens | Log step 7 not-performed "GITLAB_TOKEN not set", tell the user how to get it, continue. Lost: GitLab code-search names |
| chaos | `chaos -version` | Any OS: `go install -v github.com/projectdiscovery/chaos-client/cmd/chaos@latest`. Fallback: release binary from `https://github.com/projectdiscovery/chaos-client/releases/latest` into `recon/<project>/.tools/` | Log not-performed with reason, tell the user, continue. Lost: ProjectDiscovery chaos dataset names |
| `PDCP_API_KEY` | `python scripts/check_tools.py` | Not installable: free key from https://cloud.projectdiscovery.io | Log step 8 not-performed "PDCP_API_KEY not set", tell the user how to get it, continue. Lost: chaos dataset names |
| assetfinder | `assetfinder -h` | Any OS: `go install -v github.com/tomnomnom/assetfinder@latest`. Fallback: release binary from `https://github.com/tomnomnom/assetfinder/releases/latest` into `recon/<project>/.tools/` | Log not-performed with reason, tell the user, continue. Lost: assetfinder's sources |
| amass | `amass -version` | Any OS: `go install -v github.com/owasp-amass/amass/v4/...@master`. macOS also: `brew install amass`. Fallback: release zip for the OS/arch from `https://github.com/owasp-amass/amass/releases/latest`, unzip into `recon/<project>/.tools/`, call by full path | Log not-performed with reason, tell the user, continue. Lost: amass-only sources |
| Network access to crt.sh, GitHub, GitLab, data providers | - | - | An engine that cannot reach its source is logged `failed` with the error; tell the user, continue |

After every `go install`, the binary is in `$(go env GOPATH)/bin`. Put it on PATH for the session, then re-run the tool's check and `python scripts/check_tools.py`:

```bash
# bash / zsh
export PATH="$PATH:$(go env GOPATH)/bin"
```
```powershell
# PowerShell (after a winget install of Go the session PATH is not refreshed, so add Go's folder first)
$env:Path += ";C:\Program Files\Go\bin"
$env:Path += ";$(go env GOPATH)\bin"
```

Never wait on an interactive sudo prompt: if `sudo -n` fails, that install attempt failed; move to the next fallback.

Set secrets as environment variables, never on the command line in shared logs:

```bash
# bash / zsh
export GITHUB_TOKEN=...; export GITLAB_TOKEN=...; export PDCP_API_KEY=...
```
```powershell
# PowerShell
$env:GITHUB_TOKEN = '...'; $env:GITLAB_TOKEN = '...'; $env:PDCP_API_KEY = '...'
```

## Workflow

Each step ends with its ledger entry (template in Execution rules). An engine step is `done` when its output file exists; if the engine exited cleanly with no results and wrote no file, create the empty file and log `done --count 0`. Count lines for `--count` (`wc -l < file` in bash, `(Get-Content file | Measure-Object -Line).Lines` in PowerShell).

### 1. Confirm target and scope

Confirm `<target>` is given and in the program's scope before running anything (passive sources still send the name to third parties). No target, or not authorized: stop here. Otherwise ledger `--step "1 scope" --tool - --status done`.

### 2. Prerequisites + auto-install

```
python scripts/check_tools.py --tools-dir recon/<project>/.tools
```

It prints `[OK]`, `[MISSING TOOL]` (with the auto-install command) or `[KEY NOT SET]` per item and a Summary block; values of keys are never printed. For every `[MISSING TOOL]`: run the Auto-install command from the Prerequisites table (install Go first when `go` itself is missing; when Go cannot be installed, use the release-binary fallbacks), add the Go bin folder to PATH, re-run the tool's version check, then re-run `check_tools.py`. Do not ask before installing. Remember for each tool the install command and its result: it goes into that engine's ledger entry (`--install`, status `done-after-install` on success).

subfinder is engine 1 and must be present: work through `go install`, then the release binary, before giving up on it. Only when every install route failed: ledger step 4 `not-performed` with the install attempts and tell the user loudly in one line, e.g. `NOT PERFORMED: subdomain-passive / 4 subfinder / subfinder: binary missing; install tried: go install ...subfinder@latest -> <error>; release zip -> <error>`.

Ledger `--step "2 prerequisites" --tool check_tools.py --status done` with `--reason` listing tools that could not be installed and keys not set (status `failed` when `check_tools.py` itself could not run).

### 3. Create the output directory

`mkdir -p <outdir>` in bash, `New-Item -ItemType Directory -Force <outdir>` in PowerShell. Ledger `--step "3 outdir" --tool mkdir --status done --outputs <outdir>`.

### 4. subfinder (engine 1, always run)

```
subfinder -d <target> -all -silent -o <outdir>/<target>-subfinder.txt
```

`-all` uses every source, including slow ones (50+ sources when provider API keys are configured). Keys in `provider-config.yaml` increase coverage a lot; when none are configured, say so in the final report. Ledger `--step "4 subfinder" --tool subfinder` with `--outputs <outdir>/<target>-subfinder.txt --count <n>`.

### 5. Certificate transparency (crt.sh)

```
python scripts/crtsh.py <target> -o <outdir>/<target>-crt.txt
```

Queries `https://crt.sh/?q=%.<target>&output=json`, splits multi-name entries, strips `*.` wildcards, keeps only names under `<target>`, and retries with backoff because crt.sh frequently returns 502/504. When it exits non-zero, run it once more with `--retries 6 --timeout 120`; if that fails too, ledger `--step "5 crt.sh" --tool crtsh.py --status failed --reason "crt.sh unavailable: <error>"`, tell the user, continue.

### 6. github-subdomains (GitHub code search)

`GITHUB_TOKEN` not set: ledger `--step "6 github-subdomains" --tool github-subdomains --status not-performed --reason "GITHUB_TOKEN not set"`, tell the user (with where to get the token), continue. Otherwise:

```
github-subdomains -d <target> -o <outdir>/<target>-github.txt
```

### 7. gitlab-subdomains (GitLab code search)

`GITLAB_TOKEN` not set: ledger `--step "7 gitlab-subdomains" ... --status not-performed --reason "GITLAB_TOKEN not set"`, tell the user, continue. Otherwise (the tool prints to stdout):

```bash
# bash
gitlab-subdomains -d <target> > <outdir>/<target>-gitlab.txt
```
```powershell
# PowerShell
gitlab-subdomains -d <target> | Out-File -Encoding ascii <outdir>/<target>-gitlab.txt
```

Both code-search tools read the token from `GITHUB_TOKEN` / `GITLAB_TOKEN` when `-t` is omitted, so the token never appears on the command line (where it would be visible in shell history and process listings). Only when an old build reports a missing token, fall back to `-t "$GITHUB_TOKEN"` (bash) / `-t $env:GITHUB_TOKEN` (PowerShell), and likewise for GitLab, accepting that exposure. A 403 / rate-limit error is `failed` with the error text.

### 8. chaos (ProjectDiscovery dataset)

`PDCP_API_KEY` not set: ledger `--step "8 chaos" --tool chaos --status not-performed --reason "PDCP_API_KEY not set"`, tell the user, continue. Otherwise:

```
chaos -d <target> -silent -o <outdir>/<target>-chaos.txt
```

Older chaos-client builds read `CHAOS_KEY` instead; when chaos reports a missing key, set that variable from the same value (bash `export CHAOS_KEY="$PDCP_API_KEY"`, PowerShell `$env:CHAOS_KEY = $env:PDCP_API_KEY`) and re-run, rather than passing `-key` on the command line.

### 9. assetfinder

Fast, different sources; prints to stdout:

```bash
# bash
assetfinder --subs-only <target> > <outdir>/<target>-assetfinder.txt
```
```powershell
# PowerShell
assetfinder --subs-only <target> | Out-File -Encoding ascii <outdir>/<target>-assetfinder.txt
```

Ledger `--step "9 assetfinder" --tool assetfinder`.

### 10. amass passive

```
amass enum -passive -d <target> -timeout 30 -o <outdir>/<target>-amass.txt
```

amass is the slowest engine; `-timeout 30` (minutes) bounds it and it is still always run. Newer amass releases changed the CLI: when `-passive` or `-timeout` is rejected, read `amass enum -h` and re-run with the equivalent passive mode for that version (both attempts go in the ledger entry). Ledger `--step "10 amass" --tool amass`.

### 11. Merge and per-engine uniqueness accounting

```
python scripts/merge_passive.py <target> <outdir>
```

Reads every `<outdir>/<target>-<engine>.txt` that exists (subfinder, github, gitlab, crt, assetfinder, chaos, amass), normalises names (trim, lowercase, strip `*.` and trailing dot, drop anything not under `<target>`), handles UTF-8 and UTF-16 input, writes `<outdir>/<target>-passive-all.txt` (UTF-8, no BOM), and prints for each engine its total and the count found by ONLY that engine. It always writes `<target>-passive-all.txt`, even with 0 names, so subdomain-orchestrator finds the file. Ledger `--step "11 merge" --tool merge_passive.py --status done --outputs <outdir>/<target>-passive-all.txt --count <total>`.

Fallback only when Python could not be installed (bash; log both attempts): `cat <outdir>/<target>-*.txt | tr 'A-Z' 'a-z' | sed 's/^\*\.//; s/\.$//' | grep -E "(^|\.)<target>$" | sort -u > <outdir>/<target>-passive-all.txt`.

### 12. Final report

Print the report in the format below. Build the Performed / Not performed table from `recon/<project>/run-ledger.jsonl` (entries for this skill and target), not from memory. Ledger `--step "12 final report" --tool - --status done`.

### 13. Ledger check

Open `recon/<project>/run-ledger.jsonl` and confirm there is an entry for this target for each of steps 1-12 (steps 4-10 each name their engine). Write any entry that is absent now. Then list every `failed` / `not-performed` entry to the user, one `NOT PERFORMED: ...` line each, with the install attempt or the key to obtain. Ledger `--step "13 ledger check" --tool ledger.py --status done --count <number of failed + not-performed entries>`.

## Output

- `<outdir>/<target>-subfinder.txt`, `-crt.txt`, `-github.txt`, `-gitlab.txt`, `-chaos.txt`, `-assetfinder.txt`, `-amass.txt` - per-engine results (one file per engine that ran)
- `<outdir>/<target>-passive-all.txt` - merged, normalised, de-duplicated subdomains (input for resolution/probing; the file subdomain-orchestrator reads)
- `recon/<project>/run-ledger.jsonl`, `recon/<project>/RUN-LOG.md` - run ledger

## Final report format

```
=== Passive Enumeration Complete ===
Target: <target>
subfinder:   <total> (<unique-only> unique)   provider keys configured: <yes/no>
crt.sh:      <total> (<unique-only> unique)
github:      <total> (<unique-only> unique)
gitlab:      <total> (<unique-only> unique)
chaos:       <total> (<unique-only> unique)
assetfinder: <total> (<unique-only> unique)
amass:       <total> (<unique-only> unique)
Total unique: <count>

Performed / Not performed (from the run ledger)
| Step | Tool / technique | Status | Count | Reason / install attempt |
|---|---|---|---|---|
| 1 scope | - | done | - | |
| 2 prerequisites | check_tools.py | done | - | <tools installed / not installable, keys not set> |
| 3 outdir | mkdir | done | - | |
| 4 subfinder | subfinder | done / done-after-install / failed / not-performed | <n> | <reason; install tried -> result> |
| 5 crt.sh | crtsh.py | ... | <n> | |
| 6 github-subdomains | github-subdomains | ... | <n> | <e.g. GITHUB_TOKEN not set> |
| 7 gitlab-subdomains | gitlab-subdomains | ... | <n> | <e.g. GITLAB_TOKEN not set> |
| 8 chaos | chaos | ... | <n> | <e.g. PDCP_API_KEY not set> |
| 9 assetfinder | assetfinder | ... | <n> | |
| 10 amass | amass | ... | <n> | |
| 11 merge | merge_passive.py | ... | <total> | |
| 12 final report | - | done | - | |
| 13 ledger check | ledger.py | done | <failed + not-performed> | |

Output: <outdir>/<target>-passive-all.txt
Ledger: recon/<project>/run-ledger.jsonl
```

## Error handling

- Missing tool: auto-install, re-check, run (`done-after-install`). Install failed: ledger `not-performed` with the install attempt, one-line `NOT PERFORMED` message, continue.
- Missing API key (GitHub, GitLab, chaos): ledger `not-performed` with reason `<VAR> not set`, tell the user how to get the key, continue. subfinder without provider keys still runs; report the reduced coverage.
- Source errors or rate limits (crt.sh 5xx, GitHub 403): ledger `failed` with the error, tell the user, continue; one engine failing never ends the run.
- Stop entirely only when no target is given or the target is not confirmed in scope.

## Notes

- Execution is tool-driven rather than reasoning-heavy, so a small, fast model is sufficient when this runs as a sub-agent.
- `merge_passive.py` accepts extra engine names after `<outdir>`: when the caller has placed output of another passive source in `<outdir>/<target>-<name>.txt`, pass `<name>` so it is merged and counted (e.g. `python scripts/merge_passive.py <target> <outdir> shosubgo`).
