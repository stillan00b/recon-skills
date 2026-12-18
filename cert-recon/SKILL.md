---
name: cert-recon
description: >-
  Active TLS certificate reconnaissance (Linux, macOS, Windows). Every run grabs
  certificate SAN/CN hostnames from known apexes and live hosts with tlsx, pre-filters the
  organization's confirmed-owned IPv4 ranges on 443/8443 with naabu, sweeps them with Caduceus,
  then deterministically extracts NEW apex domains (public-suffix aware) with the cert Subject
  Organization as attribution evidence, flags internal-looking names, and classifies candidates
  OWNED / LIKELY / PARKED / UNRELATED. Missing tools are auto-installed; what still cannot run is
  logged to the run ledger. Writes
  recon/<project>/certs/apexes-owned.txt for the apex-discovery merge. Funnel step 3 pivot, run
  after apex-discovery and asn-recon (the IP sweep reads its cidrs.txt). USE WHEN pulling hostnames
  out of TLS certificates, scanning owned IP/ASN/CIDR ranges for certs, finding internal names in
  cert SANs, or mining certificate data for new apexes.
---

## Checklist

Run in this order; tick each item as its output file is written and its ledger entries are made.

- [ ] 1. Inputs: project name, known apexes (default `recon/<project>/apex/apexes-all-owned.txt`), live-host lists (`recon/<project>/subs/*/*-all-subdomains.txt` plus any file the user names), CIDR file `recon/<project>/asn/cidrs.txt`; stop only if no target is given or the target is not authorized
- [ ] 2. Prerequisite check and auto-install: `python3`, `node`, `go`, `git`, `tlsx`, `naabu`, `caduceus` (version check -> install -> version check again); log each tool
- [ ] 3. Setup: create `<outdir>/` (default `recon/<project>/certs`), write `<outdir>/apexes.txt` (known apexes) and `<outdir>/hosts.txt` (apexes + `www.` + live hosts), ASCII
- [ ] 4. tlsx pass over `hosts.txt` on 443/8443 -> `<outdir>/names-from-hosts.txt`
- [ ] 5. CIDR precondition: `recon/<project>/asn/cidrs.txt` exists and is non-empty -> IPv4 lines to `<outdir>/sweep-cidrs.txt`; if missing or empty log steps 5, 7, 8 not-performed "no confirmed-owned CIDRs"
- [ ] 6. Caduceus sanity test (tlsx proof + 3 Caduceus runs on one known HTTPS IP); if it shows the empty-output bug, build from source with the documented fix and repeat the test
- [ ] 7. naabu pre-filter of `sweep-cidrs.txt` on 443/8443 -> `<outdir>/live-ips.txt`, `<outdir>/live-ips.cidr`; on failure log it and feed the CIDRs straight to Caduceus
- [ ] 8. Caduceus sweep of the IPv4 CIDRs (JSONL, wildcards on) -> `<outdir>/caduceus.jsonl`, then the non-empty / truncation check
- [ ] 9. Run `<skill-dir>/scripts/caduceus-apexes.mjs` over both outputs -> `cert-hostnames.txt`, `new-apex-candidates.txt`, `apex-evidence.tsv`, `internal-name-candidates.txt`
- [ ] 10. Attribute every new apex candidate (OWNED / LIKELY / PARKED / UNRELATED) -> `attribution.md`, `apexes-owned.txt` (OWNED only, ASCII, no BOM)
- [ ] 11. Review internal-looking names -> `internal-names.txt`
- [ ] 12. Print the final report with the Performed / Not performed table; hand off `cert-hostnames.txt` (subdomain merge) and `apexes-owned.txt` (re-run the apex-discovery merge)
- [ ] 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every checklist step, tool and technique is performed on every run. A step is only blocked by an
  objective input fact named in that step (for example "cidrs.txt missing or empty").
- Missing or broken tool: run its Auto-install command from Prerequisites without asking, re-run
  the version check, then run the step (ledger status `done-after-install`).
- Still failing (install failed, tool errors, input fact blocks the step): never stop the run.
  (a) write a ledger entry `failed` or `not-performed` with the concrete reason and the install
  attempt, (b) tell the user at once in one line:
  `NOT PERFORMED: cert-recon / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`,
  (c) continue with the next step.
- Ledger: one entry per checklist step AND one per tool inside a step, per target:
  ```
  python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill cert-recon \
      --target <project-or-apex> --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  (Windows: `py -3` or `python`; PowerShell line continuation is a backtick.) `--step` starts with
  the checklist number. `done` requires the output file to exist: pass `--outputs` and `--count`.
  A tool that ran and found nothing is `done` with `--count 0`, not a failure.
- The run stops only when no target is given or the target is not authorized / in scope.

# cert-recon

Pull hostnames out of **TLS certificates**, actively, across the org's apexes and owned IP ranges.
Certs leak internal names, sibling brands and infra hostnames that DNS enumeration never sees. This
is the active counterpart to crt.sh (passive Certificate Transparency logs).

## Where this fits

The package funnel, stated the same way in every skill:

1. recon-acquisition-search (run first: corporate entities bought and their domains)
2. apex-discovery (brand/TLD variants, registrar/WHOIS/DNS checks, and consolidation: merges every
   `recon/<project>/*/apexes-owned.txt` into `recon/<project>/apex/apexes-all-owned.txt`)
3. pivots that find more apexes / IP space: reverse-whois-recon, **cert-recon (this skill)**,
   asn-recon, recon-tenant-domains (re-run the apex-discovery merge after them)
4. subdomain-orchestrator once per owned apex (drives subdomain-passive, subdomain-brute,
   subdomain-permutations, subdomain-prober)
5. asm-report reads `recon/<project>/`

cert-recon is a step-3 pivot. It reads the consolidated apex list from step 2 and, for the IP
sweep, `cidrs.txt` from asn-recon (run asn-recon before this skill so the file is there). Its
`apexes-owned.txt` feeds back into the apex-discovery merge.

## Three tools, three jobs (do not substitute one for the other)

- **tlsx** takes **hostnames**. It does the apex/live-host cert pass. It cannot replace Caduceus
  for IP-space sweeps.
- **naabu** finds which IPs in the owned CIDRs have 443/8443 open, so Caduceus only handshakes
  with live TLS ports.
- **Caduceus** sweeps **raw IP space**. Give it CIDRs or /32s; it connects on the given ports and
  dumps every name in every cert it finds, plus the cert Subject **Organization**. This is the only
  way to find assets that DNS enumeration of the seed apex can never reach, because nothing points
  at them by name. It cannot replace tlsx for name-driven grabs.

## Prerequisites

Check every row at step 2. Tools folder for binaries that cannot go on PATH: `recon/<project>/.tools/`
(call them by full path). After any Go install make sure the Go bin folders are on PATH for this
shell: bash `export PATH="$PATH:/usr/local/go/bin:$HOME/.local/go/bin:$(go env GOPATH)/bin"`;
PowerShell `$env:Path += ";C:\Program Files\Go\bin;$env:USERPROFILE\go\bin"`. Linux system packages
use `sudo -n` only (never an interactive prompt; if `sudo -n` fails, that attempt failed); use
`dnf` / `pacman` in place of `apt-get` on those distros.

| Need | Check | Auto-install (per OS) | If it still fails |
|------|-------|-----------------------|-------------------|
| Python 3 (runs `scripts/ledger.py`) | `python3 --version` (Windows: `py -3 --version` or `python --version`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements`. macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` | Tell the user, continue; append the same fields by hand as one line per entry to `recon/<project>/RUN-LOG.md`. Lost: machine-readable ledger. |
| Node.js 18+ (runs `scripts/caduceus-apexes.mjs`, resolves the sanity-test IP) | `node --version` | Windows: `winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements`. macOS: `brew install node`. Linux: `sudo -n apt-get install -y nodejs`, else unpack the LTS tarball from https://nodejs.org/dist/latest-v22.x/ into `$HOME/.local` and add its `bin` to PATH | Log not-performed with reason, tell the user, continue. Lost: steps 9-11 (no hostname list, no apex candidates, no hand-off files). |
| Go toolchain (installs tlsx, naabu, Caduceus) | `go version` | Windows: `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements`. macOS: `brew install go`. Linux: `sudo -n apt-get install -y golang-go`, else `mkdir -p "$HOME/.local" && curl -fsSL "https://go.dev/dl/$(curl -fsSL 'https://go.dev/VERSION?m=text' \| head -n 1).linux-amd64.tar.gz" \| tar -C "$HOME/.local" -xz` (use `linux-arm64` on ARM) | Log not-performed with reason, tell the user, continue with release binaries for tlsx and naabu. Lost: the Caduceus source build, and the IP sweep if stock Caduceus is affected by the bug. |
| git (clones Caduceus for the source build) | `git --version` | Windows: `winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements`. macOS: `brew install git`. Linux: `sudo -n apt-get install -y git`. Fallback on any OS: download and unpack `https://github.com/g0ldencybersec/Caduceus/archive/refs/heads/main.zip` | Log not-performed with reason, tell the user, continue. Lost: the Caduceus fix, and the IP sweep if the stock build is affected. |
| tlsx (ProjectDiscovery) | `tlsx -version` | `go install -v github.com/projectdiscovery/tlsx/cmd/tlsx@latest`; else download the asset for this OS/arch from https://github.com/projectdiscovery/tlsx/releases/latest and unzip it into `recon/<project>/.tools/` | Log not-performed with reason, tell the user, continue. Lost: step 4 names from hostnames, and the tlsx half of the sanity test. |
| naabu (ProjectDiscovery) | `naabu -version` | Linux first: `sudo -n apt-get install -y libpcap-dev`; macOS first: `brew install libpcap`; then all OSes: `go install -v github.com/projectdiscovery/naabu/v2/cmd/naabu@latest`; else the release asset from https://github.com/projectdiscovery/naabu/releases/latest into `recon/<project>/.tools/`. Windows, if naabu reports a missing packet driver: `winget install -e --id Insecure.Npcap --accept-source-agreements --accept-package-agreements` | Log not-performed with reason, tell the user, continue: Caduceus gets the CIDRs directly. Lost: the pre-filter only (slower sweep). |
| Caduceus (g0ldencybersec) | `caduceus -h`, then the sanity test (step 6) | `go install -v github.com/g0ldencybersec/Caduceus/cmd/caduceus@latest`; if the sanity test fails, the source build under "Caduceus: the output-loss bug and the source build" | Log step 8 not-performed with the concrete reason, tell the user, continue with the tlsx-derived names. Lost: names and apexes only visible on raw owned IP space. |
| `recon/<project>/asn/cidrs.txt` (confirmed-owned IPv4 CIDRs from [asn-recon](../asn-recon/SKILL.md)) | file exists and has at least one IPv4 CIDR line | None: this is an input fact, produced by running asn-recon for this project | Log steps 5, 7, 8 not-performed "no confirmed-owned CIDRs", tell the user (run asn-recon, then re-run cert-recon), continue. Lost: the whole IP sweep. |

No API keys or wordlists are needed. Run the commands from the engagement working directory (the
one that contains `recon/`), and call the extractor by its full path, written below as
`<skill-dir>/scripts/caduceus-apexes.mjs` (`<skill-dir>` = this skill's folder). Below,
`<caduceus>` means the Caduceus binary in use: `caduceus` from PATH, or the full path of the
source-built one (`recon/<project>/.tools/caduceus`, Windows `caduceus.exe`).

### Caduceus: the output-loss bug and the source build

**The bug.** In the affected upstream code (`pkg/scrape/scrape.go`, function `RunScrape`, in
v1.0.5), results are pushed onto a buffered output channel that a separate printer goroutine
drains and prints. `RunScrape` returns as soon as the result workers finish, without waiting for
that printer goroutine, so `main` exits while lines are still queued. Symptom:

- short scans (one IP, a /30, a small /24) print **nothing at all**, or print something only on
  some runs;
- long scans print plenty but **silently lose the last results** (the tail is truncated);
- exit code is 0 either way, so nothing tells you it happened.

A stock `go install` / release binary may be affected, which is why step 6 always runs the sanity
test, and applies this fix whenever the test fails.

**Get the source** (same commands on bash/zsh and PowerShell; auto-install git and Go first per
Prerequisites):
```
git clone https://github.com/g0ldencybersec/Caduceus.git recon/<project>/.tools/Caduceus-src
cd recon/<project>/.tools/Caduceus-src
go build ./...                 # confirms it compiles with your Go toolchain
```
If `./cmd/caduceus` does not exist in the checkout, run `go list ./...` and build the package
whose name is `main`.

**The change to make** (describe-and-apply; no ready-made diff is shipped, because the exact code
differs between versions). Open the file that defines `RunScrape` (v1.0.5: `pkg/scrape/scrape.go`)
and find the goroutine that reads the output channel and prints each result. Make `RunScrape` wait
for it to finish:

1. Create a done signal before the printer goroutine starts (a `chan struct{}`, or a second
   `sync.WaitGroup` with `Add(1)`).
2. Have the printer goroutine consume the output channel with `for ... range` so it ends when the
   channel is closed, and signal done after the loop (`close(done)` or `wg.Done()`, ideally via
   `defer`).
3. Where `RunScrape` currently waits for the result workers and returns, keep that wait, then
   `close()` the output channel exactly once (after every sender has finished, never before), and
   then block on the done signal (`<-done` or `wg.Wait()`) before returning.

If the checked-out code already waits for the printer this way, change nothing. **Build** from the
checkout into the tools folder and use that binary as `<caduceus>` from here on:
```
go build -o ../caduceus ./cmd/caduceus          # Windows: -o ../caduceus.exe
```
Then repeat the sanity test with it.

## Input

```
Project: <project>                                   (default: target slug; names recon/<project>/)
Apexes: <apex>[, <apex> ...]                         (default: recon/<project>/apex/apexes-all-owned.txt)
Live hosts: every recon/<project>/subs/*/*-all-subdomains.txt that exists, plus any hostname file the user names
CIDRs: recon/<project>/asn/cidrs.txt                 (fixed: asn-recon's confirmed-owned IPv4 output for this project)
Output dir: <outdir>                                 (default: recon/<project>/certs; an explicit outdir wins)
```

## Workflow

Shell examples use `OUT` for `<outdir>`. Bash/zsh first, PowerShell second where they differ.
On Windows PowerShell 5.1, `-Encoding utf8` writes a BOM that tlsx/naabu/Caduceus would read as
part of the first line, so every hostname/CIDR file written from PowerShell below uses
`-Encoding ascii` (or .NET `UTF8Encoding($false)`); the extractor strips a BOM itself.

### 1. Inputs

Resolve the project name and the apex list. If neither `recon/<project>/apex/apexes-all-owned.txt`
nor a user-supplied apex exists, there is no target: stop and ask for one. If the target is not
authorized / in scope for the engagement, stop. Nothing else stops this skill.

The IP sweep has one objective precondition, tested in step 5: `recon/<project>/asn/cidrs.txt`
exists and is non-empty. That file is asn-recon's build of the ASNs it confirmed as owned by this
target (asn-recon does not range-list shared cloud/CDN ASNs), so its ranges are swept without
asking anyone. A CIDR list from any other source is not swept: log it not-performed with reason
"scope not confirmed for <file>" and continue. Only IPv4 is swept; `cidrs-v6.txt` is never used.

Ledger: `--step "1 inputs" --tool none --status done --count <number of apexes>`.

### 2. Prerequisite check and auto-install

For each tool row in Prerequisites, in table order: run the Check; if it fails run the
Auto-install, then the Check again. One ledger entry per tool, `--step "2 prerequisites"
--tool <python3|node|go|git|tlsx|naabu|caduceus>`: `done` (already present),
`done-after-install` (with `--install "<cmd> -> ok"`), or `not-performed` (with `--reason` and
`--install "<cmd> -> <error>"`) followed by the one-line NOT PERFORMED message. Go on to step 3
whatever the results are; the Caduceus sanity test is step 6.

### 3. Setup

```bash
OUT="recon/<project>/certs"; mkdir -p "$OUT" "recon/<project>/.tools"
# known apexes: the consolidated list if it exists, else the apexes given as input
if [ -s "recon/<project>/apex/apexes-all-owned.txt" ]; then
  tr -d '\r' < "recon/<project>/apex/apexes-all-owned.txt" > "$OUT/apexes.txt"
else
  printf '%s\n' '<apex>' > "$OUT/apexes.txt"        # one argument per apex
fi
{ cat "$OUT/apexes.txt"; sed 's/^/www./' "$OUT/apexes.txt"
  cat recon/<project>/subs/*/*-all-subdomains.txt "<user-live-hosts-file>" 2>/dev/null; } | tr -d '\r' | grep . | sort -u > "$OUT/hosts.txt"
```
```powershell
$OUT = "recon/<project>/certs"; New-Item -ItemType Directory -Force $OUT, "recon/<project>/.tools" | Out-Null
$all = "recon/<project>/apex/apexes-all-owned.txt"
if (Test-Path $all) { Get-Content $all | Set-Content -Encoding ascii "$OUT/apexes.txt" }
else { "<apex>" | Set-Content -Encoding ascii "$OUT/apexes.txt" }   # comma-separate several apexes
$a = Get-Content "$OUT/apexes.txt"
$live = @(Get-ChildItem "recon/<project>/subs/*/*-all-subdomains.txt" -ErrorAction SilentlyContinue | Get-Content)
if (Test-Path "<user-live-hosts-file>") { $live += Get-Content "<user-live-hosts-file>" }
@($a; $a | ForEach-Object { "www.$_" }; $live) | Where-Object { $_ } |
  Sort-Object -Unique | Set-Content -Encoding ascii "$OUT/hosts.txt"
```
The live-host lists are hostname files (not subdomain-prober's `<apex>-live.txt`, which holds URLs).
When no such file exists yet, `hosts.txt` holds the apexes and their `www.` names; say so in the
ledger reason. Output: `apexes.txt`, `hosts.txt`.

Ledger: `--step "3 setup" --tool none --status done --outputs <outdir>/apexes.txt <outdir>/hosts.txt --count <hosts.txt lines>`.

### 4. Grab certs from hostnames (tlsx)

Same command on every OS:
```
tlsx -l "<outdir>/hosts.txt" -p 443,8443 -san -cn -silent -resp-only -o "<outdir>/names-from-hosts.txt"
```
Output: `names-from-hosts.txt` (one SAN/CN name per line). If tlsx exits without creating the file
(no host answered), create it empty and log `done --count 0`. If tlsx could not be installed in
step 2, log this step not-performed with that reason and continue.

Ledger: `--step "4 tlsx hosts" --tool tlsx --status done --outputs <outdir>/names-from-hosts.txt --count <lines>`.

### 5. CIDR precondition

```bash
CIDRS="recon/<project>/asn/cidrs.txt"
tr -d '\r' < "$CIDRS" 2>/dev/null | grep -E '^[0-9]{1,3}(\.[0-9]{1,3}){3}(/[0-9]{1,2})?$' | sort -u > "$OUT/sweep-cidrs.txt"
echo "sweep CIDRs: $(grep -c . "$OUT/sweep-cidrs.txt")"
```
```powershell
$CIDRS = "recon/<project>/asn/cidrs.txt"
@(Get-Content $CIDRS -ErrorAction SilentlyContinue | ForEach-Object { $_.Trim() } |
  Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}(/\d{1,2})?$' } | Sort-Object -Unique) |
  Set-Content -Encoding ascii "$OUT/sweep-cidrs.txt"
"sweep CIDRs: $(@(Get-Content "$OUT/sweep-cidrs.txt").Count)"
```
The filter keeps IPv4 CIDRs/IPs only (Caduceus walks a CIDR address by address, so an IPv6 /48
never terminates).

- **1 or more lines:** ledger `--step "5 cidr precondition" --tool none --status done --outputs <outdir>/sweep-cidrs.txt --count <n>`.
- **File missing or 0 lines:** the IP sweep has nothing to scan. Write three ledger entries with
  `--status not-performed --reason "no confirmed-owned CIDRs"`: `"5 cidr precondition"` (tool
  none), `"7 naabu pre-filter"` (tool naabu), `"8 caduceus sweep"` (tool caduceus); send the NOT
  PERFORMED line (tell the user to run asn-recon for this project, then re-run cert-recon); still
  do step 6, then go to step 9.

### 6. Caduceus sanity test and fix

Pick the test IP: walk `apexes.txt` from the top (then the `www.` names) and take the first name
whose IPv4 address presents a certificate on 443. Resolve with Node (same on every OS):
```
node -e "require('dns').lookup(process.argv[1],{family:4},(e,a)=>console.log(e?'':a))" <apex>
```
```bash
tlsx -u <ip> -p 443 -san -cn -silent          # proves the host presents a cert
for i in 1 2 3; do <caduceus> -i "<ip>/32" -p 443 -j | grep -c .; done
```
```powershell
tlsx -u <ip> -p 443 -san -cn -silent
1..3 | ForEach-Object { @(& <caduceus> -i "<ip>/32" -p 443 -j).Count }
```
Healthy build: tlsx shows names and Caduceus prints `1` or more on every run. Affected build: `0`
on some or all runs although tlsx sees a cert.

- **Healthy:** ledger `--step "6 caduceus sanity test" --tool caduceus --status done --count 3`.
- **Affected:** do the source build under "Caduceus: the output-loss bug and the source build"
  (auto-install git and Go first), then repeat the test with the built binary. Healthy now: ledger
  `--status done-after-install --install "git clone + RunScrape wait fix + go build -> ok"`.
  Still affected, or clone / patch / build could not be completed: ledger
  `"6 caduceus sanity test"` `--status failed` with the concrete reason (for example "go build
  error: <first error line>", "git and zip download both failed", "still 0 lines after fix"),
  ledger `"8 caduceus sweep"` `--status not-performed --reason "no healthy Caduceus build: <same
  reason>"`, send the NOT PERFORMED line, do step 7, then go to step 9 with the tlsx names.
- **No test IP** (no apex resolves, or none presents a cert on 443, or tlsx is missing): ledger
  `"6 caduceus sanity test"` `--status not-performed --reason "<which>"`, tell the user, and
  continue; step 8 then runs with the stock binary and its output check decides.
- **Caduceus could not be installed at all:** same two entries as "still affected", with the
  install attempts in `--install`.

### 7. naabu pre-filter on 443/8443

Blocked only by "no confirmed-owned CIDRs" (step 5). Same command on every OS:
```
naabu -l "<outdir>/sweep-cidrs.txt" -p 443,8443 -silent -o "<outdir>/live-ips.txt"
```
naabu writes `ip:port`; turn each into a /32 for Caduceus:
```bash
cut -d: -f1 "$OUT/live-ips.txt" | sort -u | sed 's#$#/32#' > "$OUT/live-ips.cidr"
```
```powershell
@(Get-Content "$OUT/live-ips.txt" | Where-Object { $_ } | ForEach-Object { ($_ -split ':')[0] + '/32' } | Sort-Object -Unique) |
  Set-Content -Encoding ascii "$OUT/live-ips.cidr"
```
Choose the sweep input for step 8:
- naabu ran and `live-ips.cidr` has 1 or more lines -> sweep `live-ips.cidr`. Ledger
  `--step "7 naabu pre-filter" --tool naabu --status done --outputs <outdir>/live-ips.txt <outdir>/live-ips.cidr --count <live IPs>`.
- naabu ran and found 0 -> ledger `done --count 0` (create the two files empty if absent), and
  sweep `sweep-cidrs.txt` directly so a naabu blind spot cannot hide the ranges.
- naabu missing after the install attempts, or it errored -> ledger `not-performed` / `failed`
  with the reason and install attempt, send the NOT PERFORMED line, and sweep `sweep-cidrs.txt`
  directly.

### 8. Sweep owned IPv4 ranges (Caduceus)

Blocked only by "no confirmed-owned CIDRs" (step 5) or "no healthy Caduceus build" (step 6); both
were already logged there. `<sweep-input>` is the file chosen in step 7.

```bash
<caduceus> -i "<sweep-input>" -p 443,8443 -t 4 -c 100 -j -wc > "$OUT/caduceus.jsonl"
```
```powershell
$cad = @(& <caduceus> -i "<sweep-input>" -p 443,8443 -t 4 -c 100 -j -wc)
[IO.File]::WriteAllLines((Join-Path (Resolve-Path $OUT).Path 'caduceus.jsonl'), [string[]]$cad, (New-Object Text.UTF8Encoding $false))
```
(Windows PowerShell 5.1 decodes native output with the console code page, so non-ASCII cert
Organization names may be mangled; run `cmd /c "<caduceus> ... > <outdir>\caduceus.jsonl"` instead
when the output contains such names.)
- `-j` JSONL. **Always use it**: plain output throws away the Subject Organization, which is the
  attribution evidence.
- `-c` concurrency; values below 100 are silently clamped up to 100.
- `-t` handshake timeout in seconds; raise it if ranges come back slow or empty.
- `-wc` include wildcards (`*.corp.example.com` names its parent zone; the extractor folds it).
- `-i` accepts a file of CIDRs/IPs, comma-separated CIDRs, or stdin.
- **IPv4 only.** Never feed IPv6 prefixes (`cidrs-v6.txt`).

**Check the output (always):**
```bash
n=$(grep -c . "$OUT/caduceus.jsonl" 2>/dev/null); n=${n:-0}; echo "caduceus lines: $n"
```
```powershell
$n = @(Get-Content "$OUT/caduceus.jsonl" -ErrorAction SilentlyContinue | Where-Object { $_.Trim() }).Count
"caduceus lines: $n"
```
- **1 or more lines:** ledger `--step "8 caduceus sweep" --tool caduceus --status done --outputs <outdir>/caduceus.jsonl --count <n>`.
  If the input was `live-ips.cidr` and `n` is far below its line count, the tail may have been
  lost: add `--reason "possibly truncated: <n> lines for <m> live IPs"` and flag it in the report.
- **0 lines, step 6 test was healthy, and naabu found 0 live IPs (or the input was the raw
  CIDRs):** re-run the step 6 test once. Healthy again -> ledger `done --count 0` with
  `--reason "sanity test passed before and after; no certs on 443/8443 in the ranges"`.
- **0 lines in any other case** (step 6 was not-performed, the re-test fails, or naabu saw live
  IPs): apply the step 6 source-build fix if it has not been applied, and run the sweep once more.
  Still 0 -> ledger `--status failed --reason "Caduceus produced no output: <detail>"`, send the
  NOT PERFORMED line, and never report it as "no certs found".

Whatever the result, continue with step 9. Output: `caduceus.jsonl`.

### 9. Extract hostnames and new apexes (deterministic, no AI)

One portable command merges both cert sources (a missing input is ignored with a warning; at least
one must exist):
```
node "<skill-dir>/scripts/caduceus-apexes.mjs" --in "<outdir>/caduceus.jsonl" --in "<outdir>/names-from-hosts.txt" --known "<outdir>/apexes.txt" --out-dir "<outdir>"
```
It normalizes case, strips `*.` and trailing dots, drops IPs/junk, is public-suffix aware for common
multi-part suffixes (`co.uk`, `com.au`, ...), and writes:
- `cert-hostnames.txt` - every unique hostname from both sources.
- `new-apex-candidates.txt` - apexes not in `apexes.txt`.
- `apex-evidence.tsv` - apex | hostname count | cert orgs | up to 5 sample hosts.
- `internal-name-candidates.txt` - names under `.internal`, `.local`, `.corp`, `.lan`, `.home.arpa`
  etc., or containing `corp.` / `internal.` / `intranet.` labels.

If a JSONL file is malformed (the script reports far fewer jsonl lines than the file has), run it
again with `--plain` added to force line-by-line parsing. `--help` prints usage. Do not swap in an
ad-hoc parser that greps for an OpenSSL-style `DNS:` prefix: Caduceus never emits it, so such a
parser silently finds zero apexes.

Ledger: `--step "9 extract apexes" --tool caduceus-apexes.mjs --status done --outputs <outdir>/cert-hostnames.txt <outdir>/new-apex-candidates.txt <outdir>/apex-evidence.tsv <outdir>/internal-name-candidates.txt --count <hostnames>`.
If neither input file exists (steps 4 and 8 both produced nothing) or Node could not be installed:
ledger steps 9, 10 and 11 `not-performed` with that reason, send the NOT PERFORMED line, go to
step 12.

### 10. Attribution (Claude reads, not counts)

For **every** line of `new-apex-candidates.txt`, reason about ownership using `apex-evidence.tsv`:
cert Subject Organization matching the target or its known subsidiaries, the same cert/wildcard
also covering known org infra, the candidate being served from an owned IP, and internal naming
conventions (`*.corp.example.com`, `vpn.`, `*.internal.`). Hosting/CDN names (cloudfront.net,
azurewebsites.net, shared-hosting certs) are UNRELATED unless the org field proves otherwise.
Classify each with a one-line reason, using the package-wide labels:

| Verdict | Meaning here |
|---------|--------------|
| `OWNED` | Strong evidence the target controls it (cert Org = target/subsidiary, served from owned IP space, shares a cert with known org infra) |
| `LIKELY` | Points to the target but not proven (e.g. no Org field, naming fits, only one weak signal) |
| `PARKED` | Tied to the target but registered with no content / for sale (parking-provider or registrar default cert, parked landing page) |
| `UNRELATED` | Hosting/CDN/shared-hosting names, third-party vendors, or another organization |

Outputs (all in `<outdir>`):
- `attribution.md` - table: candidate | evidence | verdict (all four verdicts; every candidate has
  a row, and the row count equals the line count of `new-apex-candidates.txt`).
- `apexes-owned.txt` - the apex-discovery hand-off: one registrable apex per line, **OWNED only**,
  sorted unique, ASCII, no BOM (LF or CRLF fine). Write it with the file-writing tool, or from
  PowerShell with `-Encoding ascii`. LIKELY and PARKED stay in `attribution.md` for manual review.
  The file may be empty if nothing new is OWNED; still write it.

Ledger: `--step "10 attribution" --tool claude --status done --outputs <outdir>/attribution.md <outdir>/apexes-owned.txt --count <candidates classified>`
(put the verdict split in `--reason`, e.g. "OWNED 2, LIKELY 1, PARKED 0, UNRELATED 14").

### 11. Internal names

Review every line of `internal-name-candidates.txt` plus any other non-public names seen in
`cert-hostnames.txt` (RFC1918-served, `.internal`, `.local`, `.corp`). Keep the genuine ones in
`internal-names.txt` (write the file even when it ends up empty); these are notable findings in
their own right.

Ledger: `--step "11 internal names" --tool claude --status done --outputs <outdir>/internal-names.txt --count <names kept>`.

### 12. Final report and hand-off

Print the report below (format in "Final report format"), with the Performed / Not performed table
built from this run's `cert-recon` entries in `recon/<project>/run-ledger.jsonl`, then do the
hand-off. Ledger: `--step "12 final report" --tool none --status done --outputs <outdir>/cert-hostnames.txt <outdir>/apexes-owned.txt`
(`not-performed` with the reason when step 9 could not run and those files do not exist).

### 13. Ledger check

Read `recon/<project>/run-ledger.jsonl` and confirm there is a `cert-recon` entry for each of
steps 1-12, plus one per tool: `python3`, `node`, `go`, `git`, `tlsx`, `naabu`, `caduceus` under
step 2, `tlsx` (4), `caduceus` (6), `naabu` (7), `caduceus` (8), `caduceus-apexes.mjs` (9). Add any
missing entry now with its true status. Then list every `failed` / `not-performed` entry to the
user, one NOT PERFORMED line each, with what data was lost and how to fix it. Ledger:
`--step "13 ledger check" --tool ledger.py --status done --outputs recon/<project>/run-ledger.jsonl --count <cert-recon entries>`.

## Final report format

```
=== Cert Recon Complete ===
Project: <project>   Output: recon/<project>/certs (or <outdir>)
Hosts probed (tlsx): {n}   names: {n}   [or: NOT PERFORMED - <reason>]
Confirmed-owned CIDRs: {n} ranges (~{n} IPs)   live on 443/8443 (naabu): {n}
Caduceus sweep: {n} lines from {live-ips.cidr | sweep-cidrs.txt}
  [or: NOT PERFORMED - no confirmed-owned CIDRs | no healthy Caduceus build: <reason>]
  [or: FAILED - Caduceus produced no output]  [or: possibly truncated - {n} lines for {n} live IPs]
Cert hostnames harvested: {n}
New apex candidates: {n}  ->  OWNED {n} | LIKELY {n} | PARKED {n} | UNRELATED {n}
Internal/non-public names: {n}  <-- review these

Performed / Not performed (from recon/<project>/run-ledger.jsonl)
| Step | Tool / technique | Status | Count | Reason / install attempt |
|------|------------------|--------|-------|--------------------------|
| 1 inputs | - | ... | | |
| 2 prerequisites | python3 / node / go / git / tlsx / naabu / caduceus (one row each) | ... | | |
| 3 setup | - | ... | | |
| 4 tlsx hosts | tlsx | ... | | |
| 5 cidr precondition | - | ... | | |
| 6 caduceus sanity test | caduceus (+ source-build fix) | ... | | |
| 7 naabu pre-filter | naabu | ... | | |
| 8 caduceus sweep | caduceus | ... | | |
| 9 extract apexes | caduceus-apexes.mjs | ... | | |
| 10 attribution | claude | ... | | |
| 11 internal names | claude | ... | | |
| 12 final report | - | ... | | |
| 13 ledger check | ledger.py | ... | | |

Hand-off: <outdir>/apexes-owned.txt (apex merge), <outdir>/cert-hostnames.txt (subdomain merge)
```

## Hand-off

- `apexes-owned.txt` -> re-run the apex-discovery consolidation so the new apexes land in
  `recon/<project>/apex/apexes-all-owned.txt`:
  `python3 <apex-discovery-dir>/scripts/merge_apexes.py recon/<project>` (Windows: `python` or
  `py -3`; see [apex-discovery](../apex-discovery/SKILL.md)). Then run subdomain-orchestrator on
  each newly OWNED apex.
- `cert-hostnames.txt` -> merge into subdomain results before probing (see
  [subdomain-orchestrator](../subdomain-orchestrator/SKILL.md) / [subdomain-prober](../subdomain-prober/SKILL.md)).
  The orchestrator's merge reads only its three phase files by default, so add the cert names per
  apex explicitly (the script keeps only names under `--target`, so one run per apex; the
  orchestrator's per-apex folder is `recon/<project>/subs/<apex>`):
  `python3 <subdomain-orchestrator-dir>/scripts/merge_subs.py --target <apex> --outdir recon/<project>/subs/<apex> --inputs recon/<project>/subs/<apex>/<apex>-passive-all.txt recon/<project>/subs/<apex>/<apex>-brute.txt recon/<project>/subs/<apex>/<apex>-permutations.txt <outdir>/cert-hostnames.txt`
  then run subdomain-prober on the resulting `<apex>-all-subdomains.txt`.
- The live-host input of step 3 is the orchestrator's
  `recon/<project>/subs/<apex>/<apex>-all-subdomains.txt` hostname lists, not subdomain-prober's
  `<apex>-live.txt` (that file holds URLs with scheme and port).
- asm-report picks up `recon/<project>/certs/` (`cert-hostnames.txt`, `attribution.md`) and the
  run ledger.

## Error handling

Every case below ends the same way when it cannot be fixed: ledger entry, one-line NOT PERFORMED
message, continue.

- **Caduceus emits nothing at all, or far fewer lines than expected** -> most likely the output-loss
  bug; re-run the step 6 test and apply the source-build fix. Report the sweep as FAILED or
  possibly truncated, never as "no results", unless the sanity test passed before and after.
- **`caduceus.jsonl` has lines but the extractor reports 0 hostnames from it** -> the JSON field names
  differ from the expected `domains` / `san` / `commonName` / `org`; inspect one line and adjust the
  `names` line in `scripts/caduceus-apexes.mjs`, then re-run step 9.
- Caduceus slow/empty on ranges that do serve TLS (and the sanity test passes) -> raise `-t`;
  remember `-c` under 100 is clamped to 100. Heavy CIDR sweeps can also be run from a VPS you
  control if local egress is throttled.
- tlsx slow/empty on hostnames -> confirm the ports (`-p`), and that the hosts resolve; local egress
  throttling can also be the cause, so try from a different network/VPS you control.
- naabu errors about raw sockets, privileges or a packet driver -> it could not scan; log step 7
  `failed` with the message and give Caduceus `sweep-cidrs.txt` directly.
- `go install` fails with a network or proxy error -> use the release-binary route from
  Prerequisites into `recon/<project>/.tools/`.
- A freshly installed tool is "not found" -> the shell PATH is stale; add the folders listed at the
  top of Prerequisites or call the binary by full path.
- A tool reads the first hostname/CIDR as garbage on Windows -> the list was written with a BOM;
  rewrite it with `-Encoding ascii`.
