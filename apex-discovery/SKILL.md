---
name: apex-discovery
description: >-
  Find the apex (root) domains an organization owns through brand and TLD
  variants, and build the merged apex list for a recon project. From seed
  apexes or a company name, Claude takes in acquisition apexes, runs two rounds
  of reasoning about sub-brands, products, ccTLD/gTLD variants, naming siblings
  and defensive registrations, corroborates with web search, probes every
  candidate with ProjectDiscovery httpx (auto-installed; Python fallback),
  checks RDAP/WHOIS and NS/MX for every candidate and attributes each as OWNED /
  LIKELY / PARKED / UNRELATED. Every step is mandatory and logged to the run
  ledger. Also the funnel hub: it merges every
  recon/<project>/*/apexes-owned.txt into one apexes-all-owned.txt for subdomain
  enumeration. Use for authorized recon when the user asks for brand or TLD
  variants of a domain, which root domains a company owns, to build or merge the
  apex list, or says "apex discovery", even without naming this skill.
---

## Checklist

Run these in order; every item is performed on every run and each names the file it produces in `<outdir>` (default `recon/<project>/apex`).

- [ ] 1. Collect input and confirm authorization: seeds (apexes and/or company name), project name; create `<outdir>` = `recon/<project>/apex` unless the user gave an outdir; define the ledger helper
- [ ] 2. Prerequisites + auto-install, one ledger entry per tool: Python 3.8+, ProjectDiscovery httpx (`$HTTPX_BIN` if set, else `httpx`; `-version` must report projectdiscovery), web search tool, RDAP client (`curl` / `Invoke-WebRequest`), `whois`, DNS client (`dig` / `Resolve-DnsName` / `nslookup`); install whatever is missing, re-run its version check
- [ ] 3. Acquisition intake: read `recon/<project>/acq/apexes-owned.txt` and add its apexes as seeds; if the file is absent, log not-performed "acq output missing" and run the built-in fallback acquisition search (its own ledger entry)
- [ ] 4. Round 1 candidate generation, one ledger entry per class: sub-brands & products, ccTLD/gTLD variants, typo/defensive registrations, naming-convention siblings; rationale per candidate in `candidates-notes.md`
- [ ] 5. Round 1 web-search corroboration: search for every class and every candidate; record the source URL per candidate in `candidates-notes.md`
- [ ] 6. Round 2 candidate generation (the same four classes, seeded with every brand name and domain round 1 found), one ledger entry per class
- [ ] 7. Round 2 web-search corroboration of the round 2 candidates
- [ ] 8. Normalise candidates to registrable apexes (public-suffix aware), dedupe, keep the seeds as attribution baselines, write `candidates-raw.txt` (ASCII, no BOM)
- [ ] 9. Probe every candidate with httpx -> `candidates-httpx.json`; if httpx cannot run after the install attempt, log it and run the fallback `scripts/probe_apexes.py` -> `candidates-probe.jsonl`
- [ ] 10. RDAP lookup for EVERY candidate -> `rdap/<apex>.json` + `candidates-rdap-status.tsv`; `whois` for every candidate RDAP did not answer -> `rdap/<apex>.whois.txt`
- [ ] 11. NS, MX and SPF (TXT) lookup for EVERY candidate -> `candidates-dns.txt`
- [ ] 12. Attribute every candidate from the evidence as OWNED / LIKELY / PARKED / UNRELATED (no hit-count shortcuts)
- [ ] 13. Write `attribution.md` (apex | verdict | evidence | source URL), `apexes-owned.txt` (OWNED only) and `apexes-likely.txt` (LIKELY, for manual review)
- [ ] 14. Merge: run `scripts/merge_apexes.py recon/<project>` to union every `recon/<project>/*/apexes-owned.txt` into `apexes-all-owned.txt` (+ `apexes-all-owned-sources.tsv`)
- [ ] 15. Print the final report with the "Performed / Not performed" table; name the next skills (pivots, re-run of the merge, subdomain-orchestrator)
- [ ] 16. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every step, tool, source and technique in the checklist is performed on every run. There are no reduced modes and nothing is left out by choice.
- A step is conditional only on an objective input fact (e.g. `acq/apexes-owned.txt` does not exist). When that fact blocks it, it is logged `not-performed` with the reason.
- Missing or broken tool: install it without asking (commands in Prerequisites), re-run its version check, retry the step; success after an install is logged `done-after-install`.
- Still failing (install failed, service down, step errored): (a) write a ledger entry `failed` or `not-performed` with the concrete reason and the install attempt, (b) tell the user at once in one line: `NOT PERFORMED: apex-discovery / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`, (c) continue with the next step. Never stop the run and never wait for an answer.
- Ledger: one entry per checklist step AND one per tool / source / technique inside a step, per target. `--step` starts with the checklist number. `done` requires the output file to exist (pass `--outputs` and `--count`). A tool that ran and found nothing is `done` with `--count 0`.
- Ledger command (Windows: `py -3` or `python`):
  `python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill apex-discovery --target <apex-or-org> --step "<N> <short name>" --tool <tool> --status done|done-after-install|failed|not-performed [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]`
  It appends to `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md`.
- Only two things stop the skill: no target given (no seed apex and no company name), or the target is not authorized / not in scope.

# apex-discovery

AI-native discovery of the apex (root) domains an organization owns, and the **consolidation hub** of the recon funnel. It answers "what root domains does this company actually own?" before any subdomain enumeration happens, and it owns the single merged apex list every later stage reads.

In a Claude Code skill **Claude is the model**, so there is no external LLM API call: Claude reasons about the org directly, grounds every round with web search, then validates every candidate before it is trusted.

Only run this against organizations you are authorized to test (bug bounty scope, pentest engagement, your own org).

## Place in the recon funnel

1. **recon-acquisition-search** (run first): corporate entities the org bought and their domains -> `recon/<project>/acq/`
2. **apex-discovery** (this skill, the consolidation hub after acquisitions): brand/TLD variants, probe, RDAP/WHOIS/DNS checks, and the merge of every `recon/<project>/*/apexes-owned.txt` into `recon/<project>/apex/apexes-all-owned.txt`
3. Pivots that find more apexes / IP space: **reverse-whois-recon**, **cert-recon**, **asn-recon**, **recon-tenant-domains**; then re-run this skill's merge step
4. **subdomain-orchestrator** once per owned apex (drives subdomain-passive, subdomain-brute, subdomain-permutations, subdomain-prober)
5. **asm-report** reads `recon/<project>/`

## Prerequisites

Check every row in step 2. For a missing tool run the Auto-install command for the current OS, then re-run the Check. Never use an interactive sudo prompt: if `sudo -n` fails, that install attempt failed.

| Need | Check | Auto-install (per OS) | If it still fails |
|------|-------|-----------------------|-------------------|
| **Python 3.8+** (stdlib only): ledger, `scripts/probe_apexes.py`, `scripts/merge_apexes.py` | `python3 --version` (Windows: `py -3 --version` or `python --version`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements` (else `scoop install python` / `choco install -y python`). macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`) | Log not-performed with reason, tell the user, continue. Lost: the fallback probe and the sources TSV; the merge uses the shell one-liner in step 14; ledger entries are appended by hand as JSON lines to `recon/<project>/run-ledger.jsonl` with the same fields |
| ProjectDiscovery **httpx** (Go binary): probe (status, title, TLS, IP, CDN, tech) | `"${HTTPX_BIN:-httpx}" -version` must print `projectdiscovery`. The Python `httpx` package installs an unrelated CLI with the same name; when that one answers, treat httpx as missing and install to a full path | 1) `go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest`, then use `$(go env GOPATH)/bin/httpx` (`.exe` on Windows). 2) Go missing: Windows `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements`; macOS `brew install go`; Linux `sudo -n apt-get install -y golang-go` or the go.dev tarball unpacked into `$HOME/go-dist` (add `$HOME/go-dist/go/bin` to PATH); then repeat 1. 3) Still missing: download the prebuilt release binary into `recon/<project>/.tools/` (commands in step 2) and set `HTTPX_BIN` to its full path | Log not-performed with reason, tell the user, continue with `scripts/probe_apexes.py`. Lost: CDN and tech detection |
| **Web search** (Claude Code `WebSearch` / `WebFetch` tools): corroboration and the acquisition fallback | Tool present in the session (load deferred tools first) | Not installable from a shell; retry once after loading the tool | Log not-performed "web search tool not present in session", tell the user, continue. Lost: external sources; every candidate is marked `source: model knowledge` and is never graded above LIKELY without probe or registration evidence |
| **RDAP client**: `curl` (bash) / `Invoke-WebRequest` (PowerShell, built in) | `curl --version` | Windows 10+ ships `curl.exe`; macOS ships curl; Linux: `sudo -n apt-get install -y curl` (or dnf / pacman) | Log not-performed with reason, tell the user, continue with `whois` for every candidate. Lost: structured registration JSON |
| **whois** client: fallback for every candidate RDAP does not answer | `whois --version` (Windows Sysinternals: `whois -accepteula -nobanner example.com`) | Windows: `winget install -e --id Microsoft.Sysinternals.Whois --accept-source-agreements --accept-package-agreements` (else `scoop install whois` / `choco install -y whois`). macOS: built in, else `brew install whois`. Linux: `sudo -n apt-get install -y whois` (or dnf / pacman) | Log not-performed with reason, tell the user, continue. Lost: registration evidence for TLDs without RDAP |
| **DNS client**: `dig` (bash) / `Resolve-DnsName` (PowerShell, built in); `nslookup` is the fallback on every OS | `dig -v` / `Get-Command Resolve-DnsName` / `nslookup -version` | macOS: `brew install bind`. Linux: `sudo -n apt-get install -y dnsutils` (or `sudo -n dnf install -y bind-utils` / `sudo -n pacman -S --noconfirm bind`). Windows: built in | Log not-performed with reason, tell the user, continue. Lost: NS/MX/SPF corroboration |

No API keys, wordlists or resolvers are needed.

## Input

```
Seeds: <apex>[, <apex2>...]     (one or more apexes, and/or a company name; at least one of the two)
Company name: <company>          (used for brand reasoning; derived from the seed apex when not given)
Project: <project>               (default: slug of the target, e.g. company or root domain)
Outdir: <outdir>                 (default recon/<project>/apex)
```

Rounds are fixed at **2**; both rounds always run.

Output directory: `<outdir>` = `recon/<project>/apex`, relative to the current working directory. An explicit user-supplied outdir always wins (the merge step still reads and writes under `recon/<project>/` unless told otherwise).

## Workflow

Step numbers match the checklist.

### 1. Input, setup and ledger helper

If neither a seed apex nor a company name was given, or the target is not authorized / in scope, stop here (these are the only stop conditions). `<skill-dir>` is the folder containing this SKILL.md. Shell variables do not persist between separate shell invocations: re-define them in each one.

bash (Linux/macOS):

```bash
P="recon/<project>"
OUT="$P/apex"            # or the user's outdir
mkdir -p "$OUT"
SKILL_DIR="<skill-dir>"
PY=$(command -v python3 || command -v python)
led() { "$PY" "$SKILL_DIR/scripts/ledger.py" --project-dir "$P" --skill apex-discovery --target "<target>" "$@"; }
led --step "1 input and setup" --tool shell --status done --outputs "$OUT"
```

PowerShell (Windows):

```powershell
$P = "recon/<project>"
$OUT = "$P/apex"         # or the user's outdir
New-Item -ItemType Directory -Path $OUT -Force | Out-Null
$SKILL_DIR = "<skill-dir>"
$py = if (Get-Command py -ErrorAction SilentlyContinue) { 'py' } else { 'python' }
function Add-Ledger { & $py "$SKILL_DIR/scripts/ledger.py" --project-dir $P --skill apex-discovery --target "<target>" @args }
Add-Ledger --step "1 input and setup" --tool shell --status done --outputs $OUT
```

The later steps show the bash `led ...` form; on Windows use `Add-Ledger ...` with the same arguments.

### 2. Prerequisites and auto-install

Run every Check in the Prerequisites table. For each tool write one ledger entry: `done` (present), `done-after-install` (installed now, with `--install "<cmd> -> ok"`), or `not-performed` (install failed, with `--reason` and `--install "<cmd> -> <error>"`) followed by the one-line `NOT PERFORMED: ...` message to the user. Then continue.

Resolve httpx:

bash:

```bash
HTTPX="${HTTPX_BIN:-httpx}"
"$HTTPX" -version 2>&1 | grep -qi projectdiscovery || {
  go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest && HTTPX="$(go env GOPATH)/bin/httpx"
}
"$HTTPX" -version 2>&1 | grep -qi projectdiscovery || {      # prebuilt release binary
  T="$P/.tools"; mkdir -p "$T"
  OS=$(uname -s | tr 'A-Z' 'a-z'); [ "$OS" = darwin ] && OS=macos
  ARCH=$(uname -m); case "$ARCH" in x86_64) ARCH=amd64;; aarch64|arm64) ARCH=arm64;; esac
  URL=$(curl -s https://api.github.com/repos/projectdiscovery/httpx/releases/latest | grep -io "https://[^\"]*_${OS}_${ARCH}\.zip" | head -1)
  curl -sL "$URL" -o "$T/httpx.zip" && unzip -o "$T/httpx.zip" httpx -d "$T" && chmod +x "$T/httpx" && HTTPX="$T/httpx"
}
"$HTTPX" -version        # must mention projectdiscovery
```

PowerShell:

```powershell
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
function Test-PdHttpx { try { [bool]((& $httpx -version 2>&1 | Out-String) -match 'projectdiscovery') } catch { $false } }
if (-not (Test-PdHttpx)) {
  try { go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest; $httpx = Join-Path (go env GOPATH) 'bin/httpx.exe' } catch {}
}
if (-not (Test-PdHttpx)) {                                   # prebuilt release binary
  [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
  $T = "$P/.tools"; New-Item -ItemType Directory -Force $T | Out-Null
  $rel = Invoke-RestMethod https://api.github.com/repos/projectdiscovery/httpx/releases/latest
  $url = ($rel.assets | Where-Object { $_.name -like '*_windows_amd64.zip' }).browser_download_url
  Invoke-WebRequest $url -OutFile "$T/httpx.zip" -UseBasicParsing; Expand-Archive "$T/httpx.zip" $T -Force
  $httpx = (Resolve-Path "$T/httpx.exe").Path
}
& $httpx -version        # must mention projectdiscovery
```

If Go itself is missing, run the Go install command from the table before the `go install` line, then go on to the release binary when that fails too. Ledger examples:

```bash
led --step "2 prerequisite httpx" --tool httpx --status done-after-install --install "go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest -> ok"
led --step "2 prerequisite whois" --tool whois --status not-performed --reason "whois not found" --install "sudo -n apt-get install -y whois -> sudo: a password is required"
```

Write the same kind of entry for python, web search, the RDAP client and the DNS client.

### 3. Acquisition intake

Read `recon/<project>/acq/apexes-owned.txt` (written by recon-acquisition-search). Every apex in it is an already OWNED acquisition domain: add each one to the seeds, where it serves as an attribution baseline and as a seed for brand/TLD reasoning.

```bash
led --step "3 acquisition intake" --tool acq/apexes-owned.txt --status done --outputs "$P/acq/apexes-owned.txt" --count <n>
```

If the file does not exist:

1. `led --step "3 acquisition intake" --tool acq/apexes-owned.txt --status not-performed --reason "acq output missing"` and tell the user: `NOT PERFORMED: apex-discovery / 3 acquisition intake / acq/apexes-owned.txt: acq output missing; install tried: n/a -> n/a` (add that running recon-acquisition-search gives fuller coverage).
2. Run the built-in fallback acquisition search: web-search `"<company> acquires"`, `"<company> acquisition"`, the company's Wikipedia page and its investor-relations / press pages; add each acquired company's primary domain as a candidate with `class: acquisition` and its source URL in `candidates-notes.md`. These are candidates, not seeds: they go through steps 8-12 like every other candidate. Log it: `led --step "3 fallback acquisition search" --tool websearch --status done --outputs "$OUT/candidates-notes.md" --count <n>` (or `not-performed` with the reason when web search is not present).

### 4. Round 1 candidate generation (Claude-native)

Reason about all four classes below. Do **not** invent domains: every candidate needs a stated rationale. Append one line per candidate to `<outdir>/candidates-notes.md`: `round | class | candidate | rationale | source URL`.

- **Sub-brands & products**: product lines, sub-brands, regional brands, marketing/campaign sites.
- **ccTLD / gTLD variants**: `<brand>.co.uk`, `<brand>.de`, `<brand>.io`, `<brand>.app`, etc.; the ones plausibly registered by the org.
- **Typo/defensive registrations**: look for evidence that the org registers them defensively (same registrar or redirects on known typos, brand-protection registrar on the seeds); keep the candidates that evidence supports. No evidence is a result: `done` with `--count 0`.
- **Naming-convention siblings**: `<brand>-corp.com`, `get<brand>.com`, `<brand>inc.com`.

Acquired companies come from step 3, not from this step.

One ledger entry per class:

```bash
led --step "4 round1 sub-brands-products" --tool claude-reasoning --status done --outputs "$OUT/candidates-notes.md" --count <n>
led --step "4 round1 cctld-gtld-variants" --tool claude-reasoning --status done --outputs "$OUT/candidates-notes.md" --count <n>
led --step "4 round1 defensive-registrations" --tool claude-reasoning --status done --outputs "$OUT/candidates-notes.md" --count <n>
led --step "4 round1 naming-siblings" --tool claude-reasoning --status done --outputs "$OUT/candidates-notes.md" --count <n>
```

### 5. Round 1 web-search corroboration

Run web searches for each of the four classes (e.g. `"<company>" brands`, `"<company>" products`, `"<company>" site:<cctld>`, the company's own "our brands" / legal / regional-site pages) and for every candidate that has no source yet. Add the corroborating URL to the candidate's line in `candidates-notes.md`; add any new brand names and domains the sources reveal as round 1 candidates. A candidate with no external source stays in the list marked `source: model knowledge`.

```bash
led --step "5 round1 web-search corroboration" --tool websearch --status done --outputs "$OUT/candidates-notes.md" --count <candidates with a source URL>
```

Web search not present in the session: `not-performed` with reason "web search tool not present in session", the `NOT PERFORMED` line to the user, continue.

### 6. Round 2 candidate generation

Repeat step 4 for the same four classes, using as seeds every brand name, product name and domain that round 1 and the step 3 intake produced. Round 2 always runs; a round that adds nothing is `done` with `--count 0`. Record candidates in `candidates-notes.md` with `round = 2` and write the four ledger entries with `--step "6 round2 <class>"`.

### 7. Round 2 web-search corroboration

Repeat step 5 for the round 2 candidates and log `--step "7 round2 web-search corroboration"`.

### 8. Normalise and write candidates

Reduce every candidate to its registrable apex (eTLD+1). Be public-suffix aware: `shop.<brand>.co.uk` becomes `<brand>.co.uk`, `<brand>.com.au` is already an apex; never naively take the last two labels. Lower-case, convert IDNs to punycode, dedupe, one apex per line, and write `<outdir>/candidates-raw.txt`. Include the seeds too so they act as attribution baselines (title, cert org, IP block, registrar, name servers).

When writing it from PowerShell use `-Encoding ascii` (Windows PowerShell 5.1 adds a BOM with `-Encoding utf8`, which corrupts the first host for httpx):

```powershell
$candidates | Sort-Object -Unique | Set-Content -Encoding ascii "$OUT/candidates-raw.txt"
```

```bash
led --step "8 normalise candidates" --tool claude-reasoning --status done --outputs "$OUT/candidates-raw.txt" --count <lines>
```

### 9. Probe every candidate

The probe is one HTTP(S) request to the root of each candidate apex (no port scan, no path or subdomain brute force); it is how ownership evidence is collected.

Primary, ProjectDiscovery httpx.

bash:

```bash
"$HTTPX" -l "$OUT/candidates-raw.txt" -sc -title -server -ip -cdn -td -location -json -o "$OUT/candidates-httpx.json" -silent -t 50
```

PowerShell:

```powershell
& $httpx -l "$OUT/candidates-raw.txt" -sc -title -server -ip -cdn -td -location -json -o "$OUT/candidates-httpx.json" -silent -t 50
```

`-td` is tech detection (long form `-tech-detect`). Output is JSON Lines, one object per responding host.

```bash
led --step "9 httpx probe" --tool httpx --status done --outputs "$OUT/candidates-httpx.json" --count <responding hosts>
```

Fallback, used when httpx could not be installed in step 2 or errors here. First log the httpx entry as `not-performed` / `failed` (reason + install attempt) and send the `NOT PERFORMED` line, then run the bundled stdlib probe:

```
python3 <skill-dir>/scripts/probe_apexes.py -i <outdir>/candidates-raw.txt -o <outdir>/candidates-probe.jsonl
```

On Windows use `python` or `py -3` instead of `python3`. It records resolved IPs, status code, redirect `Location`, `<title>`, `Server` header, and TLS certificate subject org / issuer / SANs (redirects are not followed; certificate details are only captured when the certificate validates). It has no CDN or tech detection, so lean more on title, cert, redirect, registrar and DNS evidence.

```bash
led --step "9 fallback probe" --tool probe_apexes.py --status done --outputs "$OUT/candidates-probe.jsonl" --count <hosts with a status code>
```

If both probes fail (for example outbound HTTP is blocked from this machine), log both as `failed` with the error, tell the user, and continue: steps 10-12 still run, and no candidate is graded OWNED on research alone.

### 10. RDAP / WHOIS for every candidate

Run this for **every** line of `candidates-raw.txt`, seeds included (the seeds give the baseline registrar, registrant and name servers). RDAP is primary; `whois` is the fallback for each candidate RDAP does not answer (many ccTLDs have no RDAP service).

bash:

```bash
mkdir -p "$OUT/rdap"; : > "$OUT/candidates-rdap-status.tsv"
while IFS= read -r d; do
  [ -z "$d" ] && continue
  code=$(curl -sL -m 20 -o "$OUT/rdap/$d.json" -w '%{http_code}' "https://rdap.org/domain/$d")
  src=rdap
  if [ "$code" != "200" ]; then
    rm -f "$OUT/rdap/$d.json"; src=whois
    whois "$d" > "$OUT/rdap/$d.whois.txt" 2>&1 || src=none
  fi
  printf '%s\t%s\t%s\n' "$d" "$code" "$src" >> "$OUT/candidates-rdap-status.tsv"
done < "$OUT/candidates-raw.txt"
```

PowerShell:

```powershell
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
New-Item -ItemType Directory -Force "$OUT/rdap" | Out-Null
$hasWhois = [bool](Get-Command whois -ErrorAction SilentlyContinue)
$status = foreach ($d in (Get-Content "$OUT/candidates-raw.txt" | Where-Object { $_ })) {
  try { Invoke-WebRequest "https://rdap.org/domain/$d" -UseBasicParsing -TimeoutSec 20 -OutFile "$OUT/rdap/$d.json"; "$d`t200`trdap" }
  catch {
    if ($hasWhois) { whois -accepteula -nobanner $d 2>&1 | Out-File -Encoding ascii "$OUT/rdap/$d.whois.txt"; "$d`trdap-failed`twhois" }
    else { "$d`trdap-failed`tnone" }
  }
}
$status | Set-Content -Encoding ascii "$OUT/candidates-rdap-status.tsv"
```

From each result note the registrar, registrant organisation (often redacted), creation date and name servers, and compare them with the seeds (a shared brand-protection registrar such as MarkMonitor or CSC is a useful signal).

```bash
led --step "10 rdap" --tool rdap.org --status done --outputs "$OUT/candidates-rdap-status.tsv" --count <candidates answered by RDAP>
led --step "10 whois fallback" --tool whois --status done --outputs "$OUT/candidates-rdap-status.tsv" --count <candidates answered by whois>
```

`whois` not installable: `not-performed` with the install attempt; list the candidates left without registration data (`none` in the status file) in the reason and in the final report.

### 11. NS / MX / SPF for every candidate

Run this for **every** line of `candidates-raw.txt`, seeds included.

bash (`dig`; when `dig` is missing after the install attempt, replace each lookup with `nslookup -type=NS "$d"` / `-type=MX` / `-type=TXT` and log dig as not-performed):

```bash
: > "$OUT/candidates-dns.txt"
while IFS= read -r d; do
  [ -z "$d" ] && continue
  {
    echo "## $d"
    echo "NS: $(dig +short NS "$d" | tr '\n' ' ')"
    echo "MX: $(dig +short MX "$d" | tr '\n' ' ')"
    echo "SPF: $(dig +short TXT "$d" | grep -i 'v=spf1' | tr '\n' ' ')"
  } >> "$OUT/candidates-dns.txt"
done < "$OUT/candidates-raw.txt"
```

PowerShell:

```powershell
$dns = foreach ($d in (Get-Content "$OUT/candidates-raw.txt" | Where-Object { $_ })) {
  $ns  = @(Resolve-DnsName $d -Type NS  -ErrorAction SilentlyContinue | Where-Object { $_.Type -eq 'NS' }  | ForEach-Object { $_.NameHost }) -join ' '
  $mx  = @(Resolve-DnsName $d -Type MX  -ErrorAction SilentlyContinue | Where-Object { $_.Type -eq 'MX' }  | ForEach-Object { $_.NameExchange }) -join ' '
  $spf = @(Resolve-DnsName $d -Type TXT -ErrorAction SilentlyContinue | Where-Object { $_.Type -eq 'TXT' } | ForEach-Object { $_.Strings -join '' } | Where-Object { $_ -match 'v=spf1' }) -join ' '
  "## $d"; "NS: $ns"; "MX: $mx"; "SPF: $spf"
}
$dns | Set-Content -Encoding ascii "$OUT/candidates-dns.txt"
```

```bash
led --step "11 dns ns-mx-spf" --tool dig --status done --outputs "$OUT/candidates-dns.txt" --count <candidates with an NS answer>
```

(`--tool Resolve-DnsName` or `nslookup` when that is what ran.) Compare with the seeds: same name servers, same MX provider / tenant, same SPF include. Many registries redact registrant data; a matching registrar plus matching name servers is useful corroboration, but on its own it is LIKELY, not OWNED.

### 12. AI asset attribution (Claude reads the evidence, not grep counts)

Read the probe output (step 9), the RDAP/WHOIS files (step 10), `candidates-dns.txt` (step 11) and `candidates-notes.md` (steps 3-7). For **each** candidate, reason about whether it genuinely belongs to the target org, citing concrete evidence: matching page title/branding, shared TLS certificate org or SANs covering known apexes, same hosting ASN/IP block as the seeds, redirect to a known apex, copyright string, favicon, registrant/registrar/name servers, MX/SPF. Classify each with the package-wide verdict labels:

| Verdict | Meaning |
|---------|---------|
| `OWNED` | Clear evidence it belongs to the org |
| `LIKELY` | Circumstantial but probable (note what would confirm it) |
| `PARKED` | Registered but no content / for sale |
| `UNRELATED` | Belongs to someone else (false positive) |

Candidates that did not respond or did not resolve are not automatically UNRELATED: if the research source is strong (e.g. the company's own site lists the domain), mark them LIKELY and note "no HTTP response". A candidate whose only support is `source: model knowledge` is never above LIKELY without probe or registration evidence. Read each result and reason about it; never reduce attribution to a hit count.

Logged together with step 13 (the verdicts live in `attribution.md`):

```bash
led --step "12 attribution" --tool claude-reasoning --status done --outputs "$OUT/attribution.md" --count <candidates attributed>
```

### 13. Write outputs

All in `<outdir>`:

- `attribution.md`: table with columns apex | verdict | evidence | source URL, one row per candidate.
- `apexes-owned.txt`: **OWNED only**, one registrable apex per line, sorted unique, ASCII, no BOM. This is this skill's hand-off file, the same format every apex-producing skill writes in its own folder. Write it even when it is empty.
- `apexes-likely.txt`: LIKELY apexes, for the user to confirm manually before they are promoted to OWNED. Write it even when it is empty.
- Working artifacts kept for the auditor: `candidates-notes.md`, `candidates-raw.txt`, `candidates-httpx.json` (or `candidates-probe.jsonl`), `rdap/`, `candidates-rdap-status.tsv`, `candidates-dns.txt`.

Never add a candidate to `apexes-owned.txt` without an attribution verdict of OWNED.

```bash
led --step "13 write attribution.md" --tool file --status done --outputs "$OUT/attribution.md" --count <rows>
led --step "13 write apexes-owned.txt" --tool file --status done --outputs "$OUT/apexes-owned.txt" --count <lines>
led --step "13 write apexes-likely.txt" --tool file --status done --outputs "$OUT/apexes-likely.txt" --count <lines>
```

### 14. Merge

Run the **merge** that makes this skill the consolidation hub. It unions every `recon/<project>/*/apexes-owned.txt` (acq, apex, revwhois, certs, tenant, ...) into `recon/<project>/apex/apexes-all-owned.txt` and records which skill folders contributed each apex in `apexes-all-owned-sources.tsv`. It is idempotent: run it again every time a pivot skill (reverse-whois-recon, cert-recon, asn-recon, recon-tenant-domains) finishes. When no other skill has written an `apexes-owned.txt` yet, the merge still runs and `apexes-all-owned.txt` equals this skill's `apexes-owned.txt`.

Primary (any OS; strips BOMs, handles CRLF, converts IDNs to punycode):

```
python3 <skill-dir>/scripts/merge_apexes.py recon/<project>
```

```bash
led --step "14 merge" --tool merge_apexes.py --status done --outputs "$P/apex/apexes-all-owned.txt" "$P/apex/apexes-all-owned-sources.tsv" --count <lines>
```

Fallback when Python could not be installed or the script errors (log the script entry as not-performed / failed first, then log the one-liner with `--tool awk` or `--tool powershell`):

bash:

```bash
P="recon/<project>"; mkdir -p "$P/apex"; LC_ALL=C awk '{sub(/\r$/,""); sub(/^[^A-Za-z0-9#]+/,""); if ($1=="" || $1 ~ /^#/) next; d=tolower($1); sub(/\.$/,"",d); print d}' "$P"/*/apexes-owned.txt | LC_ALL=C sort -u > "$P/apex/apexes-all-owned.txt"
```

PowerShell (writes without a BOM):

```powershell
$P = "recon/<project>"; New-Item -ItemType Directory -Force "$P/apex" | Out-Null; $a = @(Get-Content "$P/*/apexes-owned.txt" | ForEach-Object { ($_.Trim() -split '\s+')[0].ToLower().TrimEnd('.') } | Where-Object { $_ -and -not $_.StartsWith('#') } | Sort-Object -Unique); [IO.File]::WriteAllLines((Join-Path (Resolve-Path "$P/apex") 'apexes-all-owned.txt'), [string[]]$a, (New-Object Text.UTF8Encoding($false)))
```

The one-liners do not write `apexes-all-owned-sources.tsv` and do not convert IDNs to punycode (inputs should already be ASCII per the hand-off format); say so in the ledger reason.

### 15. Final report

Print the report in the format below, including the "Performed / Not performed" table built from this run's `apex-discovery` entries in `recon/<project>/run-ledger.jsonl`. Then log `led --step "15 final report" --tool claude --status done --outputs "$P/RUN-LOG.md"`.

### 16. Ledger check

Open `recon/<project>/run-ledger.jsonl` and confirm there is an entry for every checklist step 1-15 and for every tool, source and technique inside them (each prerequisite, acquisition intake and its fallback search, four classes x two rounds, two corroboration passes, httpx and the fallback probe when it ran, RDAP, whois, DNS, attribution, three output files, merge). Add any missing entry now with its true status. List every `failed` and `not-performed` entry to the user with its reason and install attempt, then log `led --step "16 ledger check" --tool ledger.py --status done --outputs "$P/run-ledger.jsonl" --count <entries>`.

## Final Report Format

```
=== Apex Discovery Complete ===
Project: <project>
Seeds: {seeds}   (+{n} from acq/apexes-owned.txt | acq output missing, fallback search found {n})
Rounds: 2
Candidates generated: {count}
Responded to probe: {count}   (httpx | python fallback)
RDAP/WHOIS answered: {count}/{candidates}   NS found: {count}/{candidates}
Verdicts: OWNED {n} | LIKELY {n} | PARKED {n} | UNRELATED {n}

New apexes (not in seeds): {count}
  - <apex>   (OWNED: same TLS cert org as seed)
  - <apex>   (LIKELY: same registrar + name servers, no HTTP response)
  ...

Merged: recon/<project>/apex/apexes-all-owned.txt = {count} apexes from {folders}

Performed / Not performed (from recon/<project>/run-ledger.jsonl)
| Step | Tool / technique | Status | Count | Reason / install attempt |
|------|------------------|--------|-------|--------------------------|
| 2 prerequisite httpx | httpx | done-after-install | - | go install ... -> ok |
| 3 acquisition intake | acq/apexes-owned.txt | not-performed | - | acq output missing |
| 3 fallback acquisition search | websearch | done | 4 | |
| 4 round1 sub-brands-products | claude-reasoning | done | 7 | |
| ... one row per ledger entry of this run, every tool and technique ... |

Not performed / failed: {count}  (each one also reported above as a NOT PERFORMED line)
Next: run the pivots (reverse-whois-recon, cert-recon, asn-recon, recon-tenant-domains), re-run the merge, then subdomain-orchestrator per apex.
```

## Chaining

Upstream:

- [recon-acquisition-search](../recon-acquisition-search/SKILL.md): run first; its `recon/<project>/acq/apexes-owned.txt` is taken in as seeds and included in the merge.

Pivots to run after this skill (each writes its own `recon/<project>/<folder>/apexes-owned.txt`; re-run the merge afterwards):

- [reverse-whois-recon](../reverse-whois-recon/SKILL.md): registrant pivots for more apexes (`revwhois`).
- [cert-recon](../cert-recon/SKILL.md): certificate-transparency and certificate-org pivots (`certs`); it also consumes asn-recon's CIDRs.
- [asn-recon](../asn-recon/SKILL.md): the org's ASNs and IP ranges (`asn/cidrs.txt`, `asn/cidrs-v6.txt`); it adds IP space rather than apexes.
- [recon-tenant-domains](../recon-tenant-domains/SKILL.md): apexes sharing the org's Microsoft 365 / Entra ID tenant (`tenant`).

Downstream:

- [subdomain-orchestrator](../subdomain-orchestrator/SKILL.md): subdomain enumeration, one run per line of `recon/<project>/apex/apexes-all-owned.txt` (it takes a single `Target:` apex and writes `recon/<project>/subs/<apex>`).
- [asm-report](../asm-report/SKILL.md): reads everything under `recon/<project>/`, including `apex/apexes-all-owned.txt` and `apex/attribution.md`.

## Error Handling

Every case below is logged in the ledger and reported to the user in one `NOT PERFORMED: ...` line; the run continues.

- Only a company name given (no seed apex): rounds 1 and 2 run from research alone; the attribution baselines are the first OWNED apexes confirmed by the company's own site.
- httpx missing, or the `httpx` on PATH is the Python package's CLI: auto-install (step 2) and set `HTTPX_BIN` / `$HTTPX` to the ProjectDiscovery binary's full path; if that fails, run `scripts/probe_apexes.py`.
- Probing blocked from this machine (both probes fail): log both as failed; steps 10-14 still run; candidates are graded on registration, DNS and research evidence and none is graded OWNED on research alone.
- `acq/apexes-owned.txt` missing: log not-performed "acq output missing" and run the fallback acquisition search in step 3.
- RDAP has no answer for a TLD: `whois` fallback for that candidate; neither answers -> the candidate is listed in the ledger reason and graded on the remaining evidence.
- No `*/apexes-owned.txt` from other skills yet: the merge still runs and `apexes-all-owned.txt` equals this skill's `apexes-owned.txt`.
- Never add a candidate to `apexes-owned.txt` without an attribution verdict of OWNED; LIKELY goes to `apexes-likely.txt` until confirmed.
