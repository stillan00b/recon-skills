---
name: reverse-whois-recon
description: >-
  Reverse-WHOIS apex discovery (cross-platform - Linux, macOS, Windows). Pulls current and
  historical WHOIS for seed apexes, extracts registrant pivots (organization, email, registrant
  name), reverse-queries the Whoxy API for every other domain registered with the same identity
  (capped by WHOXY_MAX_QUERIES, default 50), probes the candidates with ProjectDiscovery httpx and
  has Claude label each OWNED / LIKELY / PARKED / UNRELATED with cited evidence. Every step is
  mandatory, missing tools are auto-installed, and each step is logged to the run ledger. Writes
  recon/<project>/revwhois/apexes-owned.txt for the apex-discovery merge. USE WHEN pivoting on a
  registrant org or email, doing reverse WHOIS or WHOIS-history lookups, or finding domains a
  company registered under the same WHOIS identity. Funnel step 3 (pivot), after apex-discovery
  and before subdomain-orchestrator.
---

## Checklist

Work through these in order; each step names the file it produces in `<outdir>` (default `recon/<project>/revwhois`).

- [ ] 1. Prerequisites + auto-install: Python 3, local `whois` client, ProjectDiscovery httpx (`$HTTPX_BIN` if set, else `httpx`); check `WHOXY_API_KEY` (unset -> every Whoxy step is logged not-performed "WHOXY_API_KEY not set", the user is told where to get a key, the run continues) and read `WHOXY_MAX_QUERIES` (default 50)
- [ ] 2. Create `<outdir>` (default `recon/<project>/revwhois`, an explicit user outdir wins) and write the seed apexes to `seeds.txt` (the user's list, else `recon/<project>/apex/apexes-all-owned.txt`)
- [ ] 3. Current WHOIS for each seed apex: local `whois` (primary) -> `<apex>-whois.txt`, plus the registrar-server re-query when the registrant block is missing; Whoxy `live` (fallback when local `whois` failed for that apex) -> `<apex>-whois.json`
- [ ] 4. Historical WHOIS for each seed apex from Whoxy `history` -> `<apex>-history.json`
- [ ] 5. Extract registrant/admin/tech/billing org, email and name pivots, dropping privacy-protected values, and add `recon/<project>/acq/pivots-registrant.txt` with `--extra` -> `pivots-companies.txt`, `pivots-emails.txt`, `pivots-names.txt`
- [ ] 6. Prune noisy pivots by the stated rules (registrars, resellers, brand-protection firms, placeholder values, untied personal names) -> `pivots-pruned.txt` (what was removed and why)
- [ ] 7. Dry-run the reverse queries: count credit-spending queries against `WHOXY_MAX_QUERIES` and tell the user the numbers (no pause, no approval)
- [ ] 8. Reverse-WHOIS every kept pivot (company, email and name) via Whoxy, up to the cap -> `rev-*.json`, deduped `revwhois-candidates.txt`, `revwhois-candidates-pivots.tsv`, and `pivots-not-queried.txt` (pivots or pages left out, with the reason)
- [ ] 9. Probe every candidate with ProjectDiscovery httpx -> `revwhois-httpx.json`
- [ ] 10. Attribute each candidate OWNED / LIKELY / PARKED / UNRELATED with cited evidence -> `attribution.tsv` and `attribution.md`
- [ ] 11. Run `owned` -> `apexes-owned.txt` (OWNED only, sorted unique, ASCII)
- [ ] 12. Print the final report with the Performed / Not performed table taken from the ledger, and tell the user to re-run the apex-discovery merge
- [ ] 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every checklist step, tool and source is performed on every run, in order. Nothing is left out by choice.
- A step is only blocked by an objective fact (e.g. `WHOXY_API_KEY` not set, 0 pivots, 0 candidates); that is logged as `not-performed` with the reason.
- Tool missing or broken -> run its Auto-install commands from Prerequisites without asking -> re-run the version check -> retry the step (status `done-after-install`).
- Still failing (install failed, key missing, service down, step errored) -> write the ledger entry (`failed` or `not-performed`, concrete reason, install attempt), tell the user at once in one line, then continue with the next step. Never stop the run:
  `NOT PERFORMED: reverse-whois-recon / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`
- Never wait for approval: Whoxy credit spend is bounded by `WHOXY_MAX_QUERIES` (default 50) and whatever is left out is written to `pivots-not-queried.txt`.
- Ledger: one entry per checklist step and one per tool/source inside a step, per target (seed apex, pivot or project); `--step` starts with the checklist number. `done` needs the output file to exist (`--outputs`, `--count`); a tool that ran and found nothing is `done` with `--count 0`.
  ```
  python <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill reverse-whois-recon \
      --target <apex-or-pivot-or-project> --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
- The only stop conditions: no target given (no project / seed apex), or the target is not authorized / in scope.

# reverse-whois-recon

Find an organization's other apex domains by pivoting on **who registered them**: WHOIS registrant org / email / name -> Whoxy reverse lookup -> candidate domains -> httpx probe -> Claude attribution.

## Place in the recon funnel

1. recon-acquisition-search (corporate entities bought + their domains)
2. apex-discovery (brand/TLD variants, registrar/WHOIS/DNS checks, and consolidation: merges every `recon/<project>/*/apexes-owned.txt` into `recon/<project>/apex/apexes-all-owned.txt`)
3. Pivots that find more apexes / IP space: **reverse-whois-recon** (this skill), cert-recon, asn-recon, recon-tenant-domains; re-run the apex-discovery merge after them
4. subdomain-orchestrator once per owned apex (drives subdomain-passive, subdomain-brute, subdomain-permutations, subdomain-prober)
5. asm-report reads `recon/<project>/`

Run commands from your working directory (the one that holds, or will hold, `recon/`), not from the skill folder, so output never lands inside the skill. `<skill-dir>` means the folder containing this `SKILL.md`. Commands without a bash / PowerShell pair work the same on Linux, macOS and Windows. On some systems the Python launcher is `python3` (Linux/macOS) or `py -3` (Windows) instead of `python`.

## Prerequisites

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3.8+ (stdlib only; runs the helper and the ledger) | `python --version` (or `python3` / `py -3`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements` (else `scoop install python` / `choco install python -y`). macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`). | Log not-performed with reason, tell the user, continue. Lost: every helper step (4, 5, 7, 8, 11); steps 3 (local `whois`) and 9 still run on what exists, and ledger lines are appended by hand to `recon/<project>/RUN-LOG.md`. |
| Local `whois` client (primary source for step 3) | bash: `command -v whois` / PowerShell: `Get-Command whois` | Linux: `sudo -n apt-get install -y whois` (or `sudo -n dnf install -y whois` / `sudo -n pacman -S --noconfirm whois`). macOS: preinstalled; else `brew install whois`. Windows (Sysinternals Whois): `winget install -e --id Microsoft.Sysinternals.Whois --accept-source-agreements --accept-package-agreements`, else `scoop install whois`, else `choco install whois -y`, else download `https://download.sysinternals.com/files/WhoIs.zip`, unzip into `recon/<project>/.tools/` and call `whois64.exe` by full path. | Log not-performed with reason, tell the user, continue. Step 3 then uses the Whoxy `live` fallback for every apex (one credit each); with no key as well, current WHOIS is lost. |
| ProjectDiscovery httpx (step 9) | bash: `"${HTTPX_BIN:-httpx}" -version` / PowerShell: `$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }; & $httpx -version` (must print a ProjectDiscovery banner; the Python `httpx` package installs a CLI with the same name, which does not count) | Any OS: `go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest`, then set `HTTPX_BIN` to `$(go env GOPATH)/bin/httpx` (`httpx.exe` on Windows). Go missing: `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements` / `brew install go` / `sudo -n apt-get install -y golang-go`, then repeat. macOS also: `brew install httpx`. No Go: download the release binary with the command below and set `HTTPX_BIN` to the extracted file. | Log not-performed with reason, tell the user, continue. Lost: live evidence (status, title, TLS certificate, redirect, IP); attribution then rests on WHOIS evidence only, so no candidate without a registrant org / corporate email match can reach `OWNED`. |
| Whoxy API key in env var `WHOXY_API_KEY` (steps 3 fallback, 4, 8; history and reverse lookups consume paid credits) | bash: `test -n "$WHOXY_API_KEY" && echo set` / PowerShell: `if ($env:WHOXY_API_KEY) { 'set' }` | Nothing to install. Tell the user once: "WHOXY_API_KEY not set - create an account at https://www.whoxy.com/, buy reverse-WHOIS / history credits, copy the API key from the account page and set it as the env var `WHOXY_API_KEY`". Do not wait for an answer. | Log every Whoxy step not-performed with reason "WHOXY_API_KEY not set", tell the user, continue. Lost: historical pivots and all reverse-WHOIS candidates; the local-`whois` pivot extraction (steps 3, 5, 6, 7) still runs and `apexes-owned.txt` is still written. |
| `WHOXY_MAX_QUERIES` env var (cap on credit-spending reverse queries in step 8) | bash: `echo "${WHOXY_MAX_QUERIES:-50}"` / PowerShell: `if ($env:WHOXY_MAX_QUERIES) { $env:WHOXY_MAX_QUERIES } else { 50 }` | Nothing to install; unset means 50. | Not a failure. Pivots and pages over the cap go to `pivots-not-queried.txt` and are logged not-performed "over WHOXY_MAX_QUERIES". |

httpx release download (no Go needed; any OS; then `chmod +x` the file on Linux/macOS):

```
python -c "import json,urllib.request as u,platform as p,zipfile,io,os,sys;o={'Windows':'windows','Darwin':'macOS','Linux':'linux'}[p.system()];a={'x86_64':'amd64','AMD64':'amd64','arm64':'arm64','aarch64':'arm64'}[p.machine()];r=json.load(u.urlopen('https://api.github.com/repos/projectdiscovery/httpx/releases/latest'));url=[x['browser_download_url'] for x in r['assets'] if x['name'].endswith('_'+o+'_'+a+'.zip')][0];d=sys.argv[1];os.makedirs(d,exist_ok=True);zipfile.ZipFile(io.BytesIO(u.urlopen(url).read())).extractall(d);print(d)" recon/<project>/.tools
```

After any install, re-run the tool's Check command; only a passing check counts as installed. Never use an interactive sudo prompt: if `sudo -n` fails, that install attempt failed.

The key is set for the current shell only (environment variable; the helper reads it from there, so it never appears in a command, a file or the output):

```bash
export WHOXY_API_KEY='<your-key>'
```
```powershell
$env:WHOXY_API_KEY = '<your-key>'
```

## Input

```
Project: <project>          (slug, e.g. the company or root domain; names recon/<project>/)
Apexes:  <apex> [<apex> ...] (seed apexes; default: recon/<project>/apex/apexes-all-owned.txt)
Outdir:  default recon/<project>/revwhois (a user-supplied outdir replaces it)
```

## Workflow

The helper `<skill-dir>/scripts/whoxy_revwhois.py` wraps all Whoxy calls, parsing and the final apex list (run `python <skill-dir>/scripts/whoxy_revwhois.py --help`). Subcommands: `history`, `live`, `pivots`, `reverse`, `owned`. It reads the key from `WHOXY_API_KEY` and never prints it. Exit codes: `0` ok; `1` error (Whoxy's `status_reason` is printed, partial results are kept); `2` `WHOXY_API_KEY` not set. Every subcommand takes `--outdir <outdir>`, or `--project <project>` for the default `recon/<project>/revwhois`; the commands below use `--outdir`.

Each step ends by writing its ledger entries (see Execution rules); the entries to write are listed per step.

### 1. Prerequisites + auto-install

Run every Check in the Prerequisites table. For each failing check run its Auto-install commands in order until the check passes, then re-check. Tell the user the `WHOXY_API_KEY` message from the table when the key is not set.

Ledger: one entry each for `--tool python`, `--tool whois`, `--tool httpx`, `--tool WHOXY_API_KEY` (step name `"1 prerequisites"`). Status `done` (present), `done-after-install` (with `--install`), or `not-performed` (with `--reason` and `--install`; for the key: `--reason "WHOXY_API_KEY not set"`).

### 2. Setup and seeds

```bash
OUT="recon/<project>/revwhois"; mkdir -p "$OUT"
# seeds: the user's list ...
printf '%s\n' <apex> <apex> > "$OUT/seeds.txt"
# ... or, when the user gave none, the consolidated apex list
cp "recon/<project>/apex/apexes-all-owned.txt" "$OUT/seeds.txt"
```
```powershell
$OUT = "recon/<project>/revwhois"; New-Item -ItemType Directory -Force -Path $OUT | Out-Null
# seeds: the user's list ...
[IO.File]::WriteAllLines((Join-Path $PWD "$OUT/seeds.txt"), [string[]]@('<apex>','<apex>'), (New-Object Text.UTF8Encoding $false))
# ... or, when the user gave none, the consolidated apex list
Copy-Item "recon/<project>/apex/apexes-all-owned.txt" "$OUT/seeds.txt"
```

Output: `<outdir>` and `<outdir>/seeds.txt` (one lowercase apex per line, no BOM). Use this path wherever `<outdir>` appears below. No user list and no `apexes-all-owned.txt` means no target: that is a stop condition.

Ledger: `"2 setup"`, `--tool shell`, `--outputs <outdir>/seeds.txt --count <seed count>`.

### 3. Current WHOIS (local `whois` primary, Whoxy `live` fallback)

Primary: one text file per seed apex (the name must end in `-whois.txt` for step 5 to read it):

```bash
while read -r apex; do
  whois "$apex" > "$OUT/$apex-whois.txt" 2>&1
  grep -Eiq '^\s*(Domain Name|Registrar|Registrant)' "$OUT/$apex-whois.txt" && echo "ok $apex" || echo "FAILED $apex"
done < "$OUT/seeds.txt"
```
```powershell
Get-Content "$OUT/seeds.txt" | ForEach-Object {
  whois -accepteula $_ 2>&1 | Out-File -Encoding utf8 "$OUT/$_-whois.txt"
  if (Select-String -Quiet -Pattern '^\s*(Domain Name|Registrar|Registrant)' "$OUT/$_-whois.txt") { "ok $_" } else { "FAILED $_" }
}
```

`-accepteula` is the Sysinternals Whois flag that stops its first-run licence dialog from blocking; drop it for any other Windows `whois` build. The helper reads these files as UTF-8 with or without a BOM, or the UTF-16 that Windows PowerShell 5.1 `>` produces.

Registrar re-query (thin registries such as .com/.net): when a file has a `Registrar WHOIS Server:` line and no `Registrant` line, query that server and append the answer to the same file. Linux/macOS: `whois -h <registrar-whois-server> <apex> >> "$OUT/<apex>-whois.txt"`; Windows: `whois -accepteula <apex> <registrar-whois-server> | Out-File -Append -Encoding utf8 "$OUT/<apex>-whois.txt"`. When the file has no such line, or already has registrant lines, log the re-query not-performed with reason "no registrar referral in output" / "registrant block already present".

Fallback: for every apex printed as `FAILED` (or for all apexes when `whois` could not be installed), fetch current WHOIS from Whoxy (one credit per apex):

```
python <skill-dir>/scripts/whoxy_revwhois.py live <apex> [<apex> ...] --outdir <outdir>
```

Output: `<apex>-whois.txt` and/or `<apex>-whois.json`.

Ledger, per seed apex: `"3 current whois"` `--tool whois` (`done` with `--outputs`, or `failed` / `not-performed` with reason); `"3 registrar re-query"` `--tool whois`; and, only when the primary failed for that apex, `"3 current whois fallback"` `--tool whoxy-live` (`done`; `failed` with the printed `status_reason`; or `not-performed` with reason "WHOXY_API_KEY not set" on exit code 2).

### 4. Historical WHOIS (Whoxy)

```bash
python <skill-dir>/scripts/whoxy_revwhois.py history $(cat "$OUT/seeds.txt") --outdir "$OUT"
```
```powershell
python <skill-dir>/scripts/whoxy_revwhois.py history (Get-Content "$OUT/seeds.txt") --outdir $OUT
```

Output: `<outdir>/<apex>-history.json` per apex. One apex failing does not stop the others; the helper lists the failed ones on stderr and exits 1. (`history --live` fetches history and current WHOIS in one call; step 3 uses the separate `live` subcommand so only the apexes that need the fallback spend a credit.)

Ledger, per seed apex: `"4 historical whois"` `--tool whoxy-history`: `done` with `--outputs <apex>-history.json --count <records>`; `failed` with the `status_reason`; `not-performed` with reason "WHOXY_API_KEY not set" on exit code 2.

### 5. Extract pivots

```
python <skill-dir>/scripts/whoxy_revwhois.py pivots --outdir <outdir> --extra recon/<project>/acq/pivots-registrant.txt
```

Reads every `*-history.json`, `*-whois.json` and `*-whois.txt` in `<outdir>` and extracts **organization names**, **emails** and **contact names** from registrant, admin, technical and billing contacts. Values matching privacy/proxy patterns (`privacy|protect|proxy|redacted|private|withheld|whoisguard|gdpr|...`) are dropped. `--extra <file>` (repeatable) adds the registrant orgs/emails recon-acquisition-search wrote, one per line; always pass it: when the file does not exist the helper says so and adds nothing. No key is needed, so this step runs on the local `whois` output alone when Whoxy is unavailable.

Output: `pivots-companies.txt`, `pivots-emails.txt`, `pivots-names.txt` (one value per line; the console also shows which source each came from).

Ledger: `"5 pivot extraction"` `--tool whoxy_revwhois.py` with `--outputs` (the three files) and `--count <total pivots>`; and `"5 acquisition pivots"` `--tool pivots-registrant.txt` (`done` with the count added, or `not-performed` with reason "recon/<project>/acq/pivots-registrant.txt does not exist").

### 6. Prune pivots

Edit the three `pivots-*.txt` files yourself, no question to the user. Remove a line and record it in `<outdir>/pivots-pruned.txt` (`type<TAB>value<TAB>reason`, no BOM) when it is:

- a registrar, reseller, hosting / DNS provider, law firm or brand-protection firm (e.g. MarkMonitor, CSC, Com Laude, Safenames, GoDaddy), or an email address at such a company's domain;
- a placeholder, not an identity (`N/A`, `None`, `Domain Administrator`, `Hostmaster`, `DNS Admin`, a bare country or city);
- a personal name that never appears in the same WHOIS contact record as the target's organization name or an email at a seed apex (such names return unrelated people).

Everything else stays, including personal names tied to the target org and free-mail registrant addresses. When in doubt keep the pivot: the cap in step 8 bounds the cost and step 10 judges the results. Lines beginning with `#` in the pivot files are not queried. Write `pivots-pruned.txt` even when nothing was removed (header line `# type<TAB>value<TAB>reason` only).

Ledger: `"6 pivot pruning"` `--tool claude` `--outputs <outdir>/pivots-pruned.txt --count <pivots removed>`.

### 7. Dry-run count

```
python <skill-dir>/scripts/whoxy_revwhois.py reverse --outdir <outdir> --dry-run
```

Prints the kept pivots, the cap (`WHOXY_MAX_QUERIES`, default 50), the minimum and maximum number of credit-spending queries (one per result page; minimum = one per pivot), and marks pivots that are over the cap. It needs no key, spends nothing and writes no file. Tell the user the numbers in one line and go straight on to step 8; do not wait for approval.

Ledger: `"7 reverse dry-run"` `--tool whoxy_revwhois.py` `--count <pivots queued>` (`done`; with 0 pivots still `done` with `--count 0`).

### 8. Reverse-WHOIS every kept pivot (Whoxy)

```
python <skill-dir>/scripts/whoxy_revwhois.py reverse --outdir <outdir>
```

- Queries all three pivot types (`--types` default `company,email,name`), up to `--max-pages` result pages per pivot (default 5); each page is one credit-spending query.
- The helper never spends more than `WHOXY_MAX_QUERIES` queries (default 50; `--max-queries <n>` sets the same cap on the command line). It fetches page 1 of every pivot first, in file order (companies, emails, names), then the further pages while the cap allows, so the cap cuts extra pages before it cuts whole pivots.
- Everything left out is written to `pivots-not-queried.txt` (`type<TAB>pivot<TAB>reason`): pivots never queried or pages not fetched "over WHOXY_MAX_QUERIES (cap N)", pages beyond `--max-pages`, pivots not reached after a Whoxy error, or every pivot with "WHOXY_API_KEY not set". The file is written on every run (header only when nothing was left out), so the operator can raise `WHOXY_MAX_QUERIES` and re-run later.
- If Whoxy errors mid-run (credits exhausted, rate limit, invalid key), the candidates collected so far are still written and the helper exits 1 with the `status_reason`.
- With no key the helper writes `pivots-not-queried.txt`, leaves earlier candidate files untouched and exits 2. With 0 kept pivots it writes empty candidate files and exits 0.

Output: raw `rev-<type>-<n>-p<page>.json`, deduped `revwhois-candidates.txt` (ASCII, no BOM, ready for httpx), `revwhois-candidates-pivots.tsv` (domain -> pivot(s) that found it), `pivots-not-queried.txt`.

For reference, the helper calls `https://api.whoxy.com/?key=<key>&history=<apex>`, `...&whois=<apex>` and `...&reverse=whois&company=<url-encoded org>&mode=micro&page=<n>` (or `email=` / `name=`); domains are in `.search_result[].domain_name`. Whoxy only accepts the key as a URL parameter, so always use the helper; never paste the key into a curl command.

Ledger: `"8 reverse whois"` `--tool whoxy-reverse` `--target <project>`: `done` with `--outputs` (candidates, tsv, not-queried) and `--count <candidates>`; `failed` with the `status_reason` on exit 1 (still pass the outputs and count); `not-performed` with reason "WHOXY_API_KEY not set" on exit 2, or "0 pivots after pruning". Plus one `not-performed` entry per line of `pivots-not-queried.txt` (`--target <pivot>`, `--step "8 reverse whois"`, `--reason` = that line's reason, e.g. "over WHOXY_MAX_QUERIES (cap 50): not queried").

### 9. Probe candidates (httpx)

One HTTP(S) request set per candidate, for attribution evidence only (no port scan, no crawling, no fuzzing). Use `$HTTPX_BIN` if set, else `httpx`:

```bash
"${HTTPX_BIN:-httpx}" -l "$OUT/revwhois-candidates.txt" -sc -title -server -ip -td -location -tls-grab -json -o "$OUT/revwhois-httpx.json" -silent -t 50
```
```powershell
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
& $httpx -l "$OUT/revwhois-candidates.txt" -sc -title -server -ip -td -location -tls-grab -json -o "$OUT/revwhois-httpx.json" -silent -t 50
```

Output: `revwhois-httpx.json` (JSON lines; `-tls-grab` adds the certificate subject/SANs used as evidence in step 10). If httpx prints Python-style usage or rejects `-sc`, it is the Python `httpx` CLI: run the Auto-install, set `HTTPX_BIN` to the ProjectDiscovery binary and retry.

Ledger: `"9 httpx probe"` `--tool httpx` `--outputs <outdir>/revwhois-httpx.json --count <responding hosts>` (`done` / `done-after-install`); `not-performed` with reason "0 candidates: revwhois-candidates.txt missing or empty", or with the install attempt when httpx could not be installed; `failed` with the error text.

### 10. Attribution (Claude reads evidence, not counts)

Read `revwhois-httpx.json`, `revwhois-candidates-pivots.tsv` and the registrant data. For each candidate decide a verdict with cited evidence (same registrant org or corporate email, same TLS certificate subject/org, matching branding/title, redirect to a known apex, same IP/hosting as known assets):

| Verdict | Meaning |
|---|---|
| `OWNED` | Concrete evidence the target controls it (registrant org/corporate email match plus at least one corroborating signal, or a cert/redirect tie to a known apex). |
| `LIKELY` | Probably the target's but not proven (e.g. matched only on a personal name, or registrant match with no live corroboration). |
| `PARKED` | Registered to the target identity but parked / for sale / no content; keep for the record. |
| `UNRELATED` | Different owner (registrar, reseller, brand-protection firm, or a same-name company). |

Reverse-WHOIS is noisy (registrars and bulk registrants pollute results), so be skeptical and require concrete evidence before `OWNED`. A pivot that matched only on a personal name is at most `LIKELY` without corroboration. A pivot whose `rev-*.json` reports thousands of `total_results` and is not plainly the target's own organization is a registrar or bulk registrant: its candidates are `UNRELATED` unless another pivot or live evidence ties them to the target. When step 9 was not performed, say so in the evidence column and attribute from WHOIS evidence only.

Write the verdicts to `<outdir>/attribution.tsv`, one candidate per line, tab-separated: `apex<TAB>verdict<TAB>pivot<TAB>evidence` (the helper ignores a header line starting with `apex` and lines starting with `#`). Every candidate in `revwhois-candidates.txt` gets a line. With 0 candidates write the header line only, so step 11 still runs. Use the Write tool, Python, or in PowerShell `-Encoding ascii` / `[IO.File]::WriteAllLines(path, lines, (New-Object Text.UTF8Encoding $false))` so no BOM is added. Also write `<outdir>/attribution.md`: a readable table of apex | pivot used | verdict | evidence.

Ledger: `"10 attribution"` `--tool claude` `--outputs <outdir>/attribution.tsv <outdir>/attribution.md --count <candidates attributed>`.

### 11. Owned apex list

```
python <skill-dir>/scripts/whoxy_revwhois.py owned --outdir <outdir>
```

- `<outdir>/apexes-owned.txt`: the package hand-off file. One registrable apex per line, verdict `OWNED` only, sorted unique, ASCII (IDNs as punycode), LF, no BOM. apex-discovery merges it into `recon/<project>/apex/apexes-all-owned.txt`. It is written on every run, empty when nothing is `OWNED`.
- `<outdir>/attribution.tsv` and `<outdir>/attribution.md`: every candidate with its verdict, pivot and evidence (`LIKELY` and `PARKED` apexes live here for manual review; they are not in `apexes-owned.txt`).
- All working JSON/txt artifacts are kept in `<outdir>`.

Ledger: `"11 owned list"` `--tool whoxy_revwhois.py` `--outputs <outdir>/apexes-owned.txt --count <OWNED apexes>`.

### 12. Final report

Print the report in the format below. The Performed / Not performed table has one row per ledger entry of this run (read `recon/<project>/run-ledger.jsonl`, entries with `"skill": "reverse-whois-recon"`). Tell the user to re-run the apex-discovery merge. Ledger: `"12 final report"` `--tool claude` `--status done`.

### 13. Ledger check

Open `recon/<project>/run-ledger.jsonl` and confirm there is an entry for every checklist step 1-12 and for every tool/source named in the step sections (per seed apex for steps 3-4, per left-out pivot for step 8). Add any missing entry now with its true status. List every `failed` / `not-performed` entry to the user once more, with its reason. Ledger: `"13 ledger check"` `--tool ledger.py` `--status done --count <entries for this skill>`.

## Final Report Format

```
=== Reverse-WHOIS Recon Complete ===
Seed apexes: {n}
Pivots found: companies {n} | emails {n} | names {n}   (pruned: {n}, see pivots-pruned.txt)
Reverse queries run: {n} of cap WHOXY_MAX_QUERIES={n} (Whoxy credits used: ~{n})
Pivots not / partly queried: {n} (see pivots-not-queried.txt)
Candidates: {count}  ->  OWNED {n} | LIKELY {n} | PARKED {n} | UNRELATED {n}
New owned apexes: {count}

Performed / Not performed (from the run ledger)
| Step | Tool / technique | Target | Status | Reason / install attempt |
|---|---|---|---|---|
| 1 prerequisites | python | {project} | done | |
| 3 current whois | whois | {apex} | done | |
| 3 current whois fallback | whoxy-live | {apex} | not-performed | WHOXY_API_KEY not set |
| 4 historical whois | whoxy-history | {apex} | done | |
| 8 reverse whois | whoxy-reverse | {pivot} | not-performed | over WHOXY_MAX_QUERIES (cap 50): not queried |
| 9 httpx probe | httpx | {project} | done-after-install | go install ... -> ok |
| ... one row per ledger entry ... |

Output: recon/<project>/revwhois/apexes-owned.txt
Ledger: recon/<project>/run-ledger.jsonl, recon/<project>/RUN-LOG.md
Next: re-run the apex-discovery merge, then subdomain-orchestrator per owned apex
```

## Error Handling

Each case is logged in the ledger, reported to the user in one `NOT PERFORMED:` line, and the run continues with the next step.

- `WHOXY_API_KEY` not set (helper exit code 2) -> steps 3-fallback, 4 and 8 are not-performed with reason "WHOXY_API_KEY not set"; tell the user where to get a key (Prerequisites); steps 3 (local `whois`), 5, 6, 7, 10, 11 still run.
- Whoxy `status != 1` (helper exit code 1) -> log `failed` with the printed `status_reason` (out of credits, invalid key, rate limit); never report it as "no results". Partial results are kept and used.
- Pivots over `WHOXY_MAX_QUERIES` -> listed in `pivots-not-queried.txt`, logged not-performed "over WHOXY_MAX_QUERIES"; tell the user they can raise the env var and re-run step 8.
- All registrant data privacy-protected (0 pivots) -> step 8 not-performed "0 pivots after pruning", step 9 not-performed "0 candidates"; steps 10-11 write the header-only `attribution.tsv` and an empty `apexes-owned.txt`; point the user to [cert-recon](../cert-recon/SKILL.md).
- `whois` missing and not installable -> Whoxy `live` for every apex (step 3 fallback).
- `httpx` prints Python-style usage or rejects `-sc` -> it is the Python `httpx` CLI; install the ProjectDiscovery binary and set `HTTPX_BIN`.

## Chaining

- In: seed apexes from [apex-discovery](../apex-discovery/SKILL.md) (`recon/<project>/apex/apexes-all-owned.txt`); registrant pivots from [recon-acquisition-search](../recon-acquisition-search/SKILL.md) (`recon/<project>/acq/pivots-registrant.txt`, read by `pivots --extra`).
- Out: `recon/<project>/revwhois/apexes-owned.txt`. Re-run the apex-discovery merge so it lands in `recon/<project>/apex/apexes-all-owned.txt`, then run [subdomain-orchestrator](../subdomain-orchestrator/SKILL.md) once per owned apex (it takes a single `Target:` apex). [asm-report](../asm-report/SKILL.md) reads `attribution.md` and `apexes-owned.txt` from `recon/<project>/revwhois/`.
