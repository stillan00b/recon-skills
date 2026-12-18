---
name: asm-report
description: >
  Builds an ARCANUM-branded Attack Surface Management (ASM) report: one self-contained HTML
  file plus its PDF. Mode A (recon/<project>/subs/*/<apex>-live.json exists): reads
  recon/<project>/ (acq, apex, revwhois, certs, asn, tenant, subs/<apex>) with no
  traffic to the target. Mode B (no such file): first runs a passive sweep (subfinder + crt.sh,
  dnsx, httpx). Every step is mandatory and ledger-logged, missing tools are auto-installed, and
  a Run Coverage section lists whatever failed or was not performed. Writes recon/<project>/asm.
  Cross-platform Python helpers plus PowerShell equivalents. USE WHEN the user wants an "asm
  report", "attack surface report", "asset inventory deliverable", "write up the recon", "build
  the recon report", "passive ASM of <domain>", "what's exposed for <domain>" or an external
  attack-surface map. Invoked as /asm-report <domain-or-company | recon directory>. Not a
  pentest or single-finding writeup.
---

## Checklist

Work through these in order; each step names its output and gets its ledger entries.

- [ ] 1. Scope, target and mode: confirm authorization, the apex domain(s), `<project>` and `<outdir>` (default `recon/<project>/asm`); mode is decided by a file check: **Mode A** when `recon/<project>/subs/*/<apex>-live.json` exists, otherwise **Mode B**.
- [ ] 2. Prerequisites and auto-install: Python 3, a Chromium-based browser (Chrome, Chromium, Edge or Brave); in Mode B also Go, `subfinder`, `dnsx`, ProjectDiscovery httpx (`$HTTPX_BIN` if set, else `httpx`; not the Python `httpx`) and `curl`. Install whatever is missing, re-run its version check.
- [ ] 3. Evidence inventory under `recon/<project>/`: `subs/<apex>/<apex>-live.json`, `<apex>-all-subdomains.txt`, the prober triage lists and enum report, `apex/apexes-all-owned.txt` + `apex/attribution.md`, `acq/`, `revwhois/`, `certs/`, `asn/`, `tenant/`, `screens/`, `findings/*.finding.json`, `SUMMARY.md`; one ledger entry per input.
- [ ] 4. Mode B collect - subfinder provider API keys check (`provider-config.yaml`), per apex.
- [ ] 5. Mode B collect - `subfinder -all` passive enumeration, per apex -> `<outdir>/<apex>/subs.txt`.
- [ ] 6. Mode B collect - crt.sh certificate-transparency query (3 attempts), per apex -> merged into `subs.txt`.
- [ ] 7. Mode B collect - `dnsx` resolution with explicit resolvers, per apex -> `<outdir>/<apex>/resolved.txt`.
- [ ] 8. Mode B collect - httpx probe (status, title, tech, IP, CNAME, web server, TLS grab, redirects), per apex -> `<outdir>/<apex>/httpx.jsonl`. Steps 4-8 are one run of `scripts/asm_collect.py` (fallback `scripts/asm-collect.ps1`) per apex; `collect-status.json` gives the ledger entries.
- [ ] 9. Stats: `scripts/asm_stats.py` over every httpx/subs file -> `<outdir>/asm-stats.json` (apexes, subdomains, unique live hosts, IPs, technologies, status distribution, TLS-flagged hosts).
- [ ] 10. Reconcile the computed numbers against `SUMMARY.md` and every `<apex>-enum-report.txt`; record each discrepancy.
- [ ] 11. Discovery funnel and per-host status distribution.
- [ ] 12. Surface category for every live host (prod / non-prod / auth / api / internal / parked).
- [ ] 13. Exposure themes, all 8, each judged and logged on its own: 13.1 subdomain-takeover candidates, 13.2 non-production exposure, 13.3 authentication / admin portals, 13.4 sensitive / internal-looking surface, 13.5 legacy / EOL technology, 13.6 technology and version disclosure, 13.7 TLS / certificate issues, 13.8 surface sprawl.
- [ ] 14. TLS confirmation with `curl -kvI` for every TLS-flagged host (Mode B) -> `<outdir>/tls-confirm/<host>.txt`.
- [ ] 15. Finding sidecars: map every `findings/*.finding.json` to an observation card.
- [ ] 16. Asset inventory: one row per unique live host, none left out.
- [ ] 17. Third-party / vendor footprint table plus the technology and infrastructure picture.
- [ ] 18. Attribution notes: why each apex / asset group is in scope (acq, revwhois, certs, asn, tenant, `apex/attribution.md`); LIKELY apexes listed as unconfirmed.
- [ ] 19. Recommendations P1-P4, each tied to its observation(s).
- [ ] 20. "Where to look first" shortlist (3-7 hosts or groups) for the next testing phase.
- [ ] 21. Run coverage: `scripts/run_coverage.py` over `recon/<project>/run-ledger.jsonl` (and `AUDIT.md` / `audit.json` when present) -> `<outdir>/run-coverage.html`, `.md`, `.json`.
- [ ] 22. Build HTML: fill every `{{PLACEHOLDER}}` of `assets/asm-template.html` with components from `references/asm-components.html`, append `run-coverage.html` to the methodology value; write `<outdir>/asm-<target>-<date>.html` as UTF-8.
- [ ] 23. Quality checks, all 9: 23.1 no leftover placeholders or logo tokens, 23.2 no "armada", 23.3 eyebrow / logos / footer, 23.4 live-host count == table rows == `live_hosts_unique`, 23.5 every observation card complete and free of CVSS / exploitation, 23.6 mode rule (A: no traffic to the target; B: failed sources named), 23.7 offline-openable (no external fetches), 23.8 Run Coverage section present and matches the ledger, 23.9 PDF exists and is non-trivial in size (run after step 24).
- [ ] 24. PDF: `scripts/html_to_pdf.py` (fallback `scripts/html-to-pdf.ps1` on Windows) -> `<outdir>/asm-<target>-<date>.pdf`; no browser found -> install one, retry.
- [ ] 25. Run coverage refresh: re-run `scripts/run_coverage.py --update-html`; when it reports `changed`, render the PDF again.
- [ ] 26. Final report in chat: file paths, headline numbers, top observations, and the "Performed / Not performed" table from `<outdir>/run-coverage.md`.
- [ ] 27. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user.

## Execution rules (mandatory)

- Every step, tool, source and technique in the checklist is performed on every run. A step is
  held back only by an objective input fact named in its section (e.g. Mode A: steps 4-8 send no
  traffic; no `findings/*.finding.json` exists); that is logged as `not-performed` with the fact
  as the reason.
- Missing or broken tool: install it without asking (Prerequisites, column "Auto-install"),
  re-run its version check, then run the step (ledger status `done-after-install`).
- Still failing (install failed, key missing, service down, step errored): the run does NOT
  stop. (a) write a ledger entry `failed` or `not-performed` with the concrete reason and the
  install attempt, (b) tell the user at once in one line:
  `NOT PERFORMED: asm-report / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`,
  (c) continue with the next step.
- Ledger: one entry per checklist step AND one per tool / source / technique inside it, per
  target. `--step` starts with the checklist number. `done` needs the output file to exist
  (`--outputs`, `--count`); a tool that ran and found nothing is `done` with `--count 0`.

  ```
  python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill asm-report \
      --target <apex-or-org> --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```

  (Windows: `py -3` or `python`.) It appends to `recon/<project>/run-ledger.jsonl` and
  `recon/<project>/RUN-LOG.md`.
- Only two things stop the skill: no target given, or the target is not authorized / in scope.
  Active steps (5-8, 14) run only against apexes confirmed owned / in scope; anything else is
  logged `not-performed` with reason "scope not confirmed for <x>" and the run continues.

# Attack Surface (ASM) Report

Turns external recon into a client-ready **Attack Surface report** (brand it as
your own via the `{{ORG_NAME}}` placeholder):

- `asm-<target>-<date>.html` - self-contained, branded, opens offline in any browser
- `asm-<target>-<date>.pdf` - print-quality PDF of the same HTML, produced on every run

This is an **ASM deliverable**: an inventory of the external surface plus surface-level
**exposure observations** with hardening guidance. It is **not** a pentest report and carries
**no CVSS findings, no exploitation, no proof-of-exploit**.

**Where it fits.** Recon funnel: 1 recon-acquisition-search (corporate entities bought + their
domains) -> 2 apex-discovery (brand/TLD variants, registrar/WHOIS/DNS checks, and consolidation
of every `recon/<project>/*/apexes-owned.txt` into `recon/<project>/apex/apexes-all-owned.txt`)
-> 3 pivots that find more apexes/IP space: reverse-whois-recon, cert-recon, asn-recon,
recon-tenant-domains (re-run the apex-discovery merge after them) -> 4 subdomain-orchestrator
once per owned apex (drives subdomain-passive, subdomain-brute, subdomain-permutations,
subdomain-prober) -> **5 asm-report** (this skill) reads `recon/<project>/` and writes
`recon/<project>/asm/`. It also works standalone: with nothing but a domain the file check of
step 1 selects Mode B.

## Prerequisites

Step 2 runs every "Check"; a failed check triggers the "Auto-install" command for the OS, then
the check again. In Mode A the Mode B rows are not checked (steps 4-8 and 14 send no traffic).

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3.8+ (stdlib only): all `scripts/*.py`, the ledger | `python3 --version` (Windows: `python --version` or `py -3 --version`) | Windows: `winget install -e --id Python.Python.3.12 --silent --accept-source-agreements --accept-package-agreements`. macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`) | The ledger itself needs Python, so tell the user in chat for every step, then continue with the `.ps1` forms (collect, PDF). Lost: `asm-stats.json` (compute the numbers by hand from the httpx file), the generated Run Coverage section, all ledger entries |
| PowerShell 5.1+ / 7: fallback form of the collector and the PDF step when the Python form fails | `$PSVersionTable.PSVersion` (`pwsh -v` on macOS / Linux) | Windows: built in. macOS: `brew install --cask powershell`. Linux: `sudo -n snap install powershell --classic` | log not-performed with reason, tell the user, continue. Lost: nothing while the Python forms work |
| Go (Mode B; builds the three tools below) | `go version` | Windows: `winget install -e --id GoLang.Go --silent --accept-source-agreements --accept-package-agreements`. macOS: `brew install go`. Linux: `sudo -n apt-get install -y golang-go` (or dnf / pacman), else tarball into `$HOME`: `mkdir -p $HOME/.local && curl -sSL "https://go.dev/dl/$(curl -sSL 'https://go.dev/VERSION?m=text' \| head -n1).linux-amd64.tar.gz" \| tar -C $HOME/.local -xz && export PATH=$HOME/.local/go/bin:$PATH` | log not-performed with reason, tell the user, continue. Lost: nothing by itself; `pd_install.py` then downloads prebuilt release binaries |
| `subfinder` (Mode B, step 5) | `subfinder -version` | Any OS: `python3 scripts/pd_install.py subfinder --tools-dir recon/<project>/.tools` (runs `go install -v github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest`, else downloads the release binary for the OS/arch into the tools dir) | log not-performed with reason, tell the user, continue. Lost: names from subfinder's passive sources; `subs.txt` holds crt.sh names and the apex only |
| `dnsx` (Mode B, step 7) | `dnsx -version` | Any OS: `python3 scripts/pd_install.py dnsx --tools-dir recon/<project>/.tools` (`go install -v github.com/projectdiscovery/dnsx/cmd/dnsx@latest`, else release binary) | log not-performed with reason, tell the user, continue. Lost: `resolved.txt` and the "names resolved" funnel number; httpx then probes every name of `subs.txt` directly |
| ProjectDiscovery `httpx` (Mode B, step 8) | `"${HTTPX_BIN:-httpx}" -version` (PowerShell: `& $httpx -version`, see below) must print `Current Version: v1.x`, not a Python error / usage text | Any OS: `python3 scripts/pd_install.py httpx --tools-dir recon/<project>/.tools` (`go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest`, else release binary), then set `HTTPX_BIN` to the printed path | log not-performed with reason, tell the user, continue. Lost: all live-host data of the run (stats, asset inventory and the 8 themes are empty; the report says so) |
| `curl` (Mode B, step 14) | `curl --version` (Windows PowerShell 5.1: `curl.exe --version`; plain `curl` there is an alias for `Invoke-WebRequest`) | Windows 10+: built in; else `winget install -e --id cURL.cURL --silent --accept-source-agreements --accept-package-agreements`. macOS: built in; else `brew install curl`. Linux: `sudo -n apt-get install -y curl` (or dnf / pacman) | log not-performed with reason, tell the user, continue. Lost: the second confirmation of TLS issues; theme 13.7 rests on the httpx `tls` data alone |
| Chrome, Chromium, Edge or Brave (step 24) | `python3 scripts/html_to_pdf.py <html>` exits with "No Chrome/Chromium/Edge found" when none exists | Windows: Edge is built in (`%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe`); if it is absent `winget install -e --id Google.Chrome --silent --accept-source-agreements --accept-package-agreements`. macOS: `brew install --cask chromium`. Linux: `sudo -n apt-get install -y chromium` (or `chromium-browser`), else `sudo -n snap install chromium` | log not-performed with reason, tell the user, continue. Lost: the PDF only; the HTML prints to PDF from any browser |
| subfinder provider API keys (Mode B, step 4) | `collect-status.json` entry `subfinder-provider-keys` (counts key entries in `provider-config.yaml`: `$HOME/.config/subfinder/` on Linux, `$HOME/Library/Application Support/subfinder/` on macOS, `%APPDATA%\subfinder\` on Windows) | None possible: keys are per-account secrets. Tell the user how to get them: `subfinder -ls` lists the sources, each source's site issues a key (several are free), keys go under the source name in `provider-config.yaml` | log not-performed with reason "no provider API keys in provider-config.yaml", tell the user, continue. Lost: names from subfinder's keyed sources; step 5 still runs every keyless source |

Install rules: never an interactive prompt. `sudo -n` that fails means that install attempt
failed; go on to the next listed command, then to "If it still fails". After every install
re-run the check. `pd_install.py` prints one line per tool
(`INSTALL <tool>: <command> -> <result> | path=<full path>`): copy it into the ledger's
`--install` value and call the tool by that path. Binaries land in `$(go env GOPATH)/bin`
(found by the collectors on their own) or in `recon/<project>/.tools/` (set `PD_BIN_DIR` to it).

No wordlists, resolver files or other API keys are needed. dnsx gets resolvers explicitly
(`1.1.1.1,8.8.8.8,9.9.9.9` by default; override with `--resolvers` / `-Resolvers`).

**httpx name clash:** the Python package `httpx` installs its own `httpx` command, which often
shadows ProjectDiscovery's on PATH. Rule: use `$HTTPX_BIN` if it is set, else `httpx`. Set
`HTTPX_BIN` to the full path of the ProjectDiscovery binary (commonly `$HOME/go/bin/httpx`,
Windows `$HOME\go\bin\httpx.exe`) whenever the clash exists. When you run httpx by hand:

```bash
"${HTTPX_BIN:-httpx}" -version
```

```powershell
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
& $httpx -version
```

Both collector scripts honour `HTTPX_BIN` (or an explicit `--httpx <path>` / `-HttpxPath <path>`).
Without it they pass over PATH hits that look like a Python install (path contains
python/pipx/site-packages/Scripts, or the file is a tiny console-script shim under 1 MB rather
than a Go binary). Env var `PD_BIN_DIR` (or `--bin-dir` / `-BinDir`) points at a folder holding
all three tools (commonly `$HOME/go/bin`, or `recon/<project>/.tools`).

## Bundled files (paths relative to this skill folder)

- `assets/asm-template.html` - **use this for output**: self-contained template, unbranded
  `{{ORG_NAME}}` wordmark, `{{PLACEHOLDER}}` markers, inline CSS, no external fetches, print CSS,
  and a built-in filter box for the asset table.
- `assets/asm-skeleton.html` - editable design source. Only touch it to change the design, then
  re-bake (see Maintenance). To add your own logo, drop an `<img>` in the masthead here and re-bake.
- `references/asm-components.html` - exact markup for meta cells, stat cards, observation cards,
  asset rows, vendor rows, recommendation items and the Run Coverage block. Copy verbatim.
- `scripts/asm_collect.py` / `scripts/asm-collect.ps1` - passive collection pipeline ->
  `subs.txt`, `resolved.txt`, `httpx.jsonl`, `collect-status.json`.
- `scripts/pd_install.py` - installs missing `subfinder` / `dnsx` / `httpx` (`go install`, else
  the prebuilt release binary into a user-writable tools folder).
- `scripts/asm_stats.py` - offline: dedupes httpx rows by hostname and prints the report numbers.
- `scripts/run_coverage.py` - offline: builds the Run Coverage section and the
  "Performed / Not performed" table from the run ledger and the audit file.
- `scripts/html_to_pdf.py` / `scripts/html-to-pdf.ps1` - HTML -> PDF via headless Chromium.
- `scripts/ledger.py` - appends one entry to `recon/<project>/run-ledger.jsonl` and `RUN-LOG.md`.
- `scripts/rebake_template.py` - rebuilds the template from the skeleton + PNGs.

Commands below write script paths relative to this skill folder (`scripts/...`). Run them from
the working directory that holds `recon/` with the skill's path in front
(`<skill-dir>/scripts/...`), or `cd` into the skill folder and give absolute input and output
paths. Output always goes to `<outdir>`, never into the skill folder.

## Brand rules (do not break)

- Brand is **ARCANUM Information Security**. Use the template's tokens, never invent colours:

  | Token | Value | Use |
  |---|---|---|
  | `--arc-night` | `#0e0b14` | page ground |
  | `--arc-ink` | `#1a1a22` | panels and cards |
  | `--arc-amethyst` | `#9966CC` | primary accent |
  | `--arc-indigo` | `#562997` | gradient anchor |
  | `--arc-magenta` | `#BA258A` | emphasis / alert accent |
  | `--arc-plum` | `#910683` | gradient anchor |

- Masthead carries the **{{ORG_NAME}}** text wordmark (fill it, or add your own logo in the skeleton).
- No internal-tool marks or vendor-specific iconography appear in the output.
- Eyebrow document type is **"Attack Surface Report"**, never "Security Finding".
- Brand classes are `arc-*`, ASM components are `asm-*`. Use only classes that exist in the
  template and `references/asm-components.html`.

## Honesty rules

A recon report that overstates is worse than no report.

- Recon proves **exposure**, never vulnerability. Label observations as leads or candidates to
  verify; when a finding sidecar has a `status` field, use its wording.
- Never invent a host, status code, technology, IP or screenshot. If the evidence lacks it,
  omit the claim. A stat that cannot be computed from the artifacts is omitted, never guessed.
- If a pre-written summary (e.g. `SUMMARY.md`) disagrees with what you compute from the raw
  evidence, trust the raw evidence and note the discrepancy in section 07.
- State the scope boundary explicitly, including what was deliberately NOT examined.
- Don't pad: a clean surface gets few observation cards, mostly Informational.

## Step 1 - Scope, target and mode

**Authorization.** The target must be one the user is authorized to assess (their own asset, a
client with a signed scope, or a public bug-bounty program whose scope includes it): stated in
the request, or evident from the funnel output already under `recon/<project>/`. If it is
neither, stop and say so (stop condition "not authorized / in scope").

**Target.** `<project>` defaults to the target's slug (company name or root domain); an explicit
recon directory from the user is used as `recon/<project>`. `<outdir>` defaults to
`recon/<project>/asm`; an explicit outdir from the user always wins. The in-scope apexes are, in
this order: the lines of `recon/<project>/apex/apexes-all-owned.txt` when that file exists, else
the folder names under `recon/<project>/subs/`, else the apex the user gave. A company name with
none of the three is the stop condition "no target given".

**Mode - decided by a file check, not by preference:**

```bash
ls recon/<project>/subs/*/*-live.json 2>/dev/null
```

```powershell
Get-ChildItem recon/<project>/subs/*/*-live.json -ErrorAction SilentlyContinue
```

- **Mode A - existing evidence.** At least one `recon/<project>/subs/<apex>/<apex>-live.json`
  exists. The report is built from the evidence on disk; nothing is scanned, resolved or probed
  (steps 4-8 and 14 are each logged `not-performed`, reason
  "Mode A: subs/*/<apex>-live.json exists, no traffic to the target"). An in-scope apex that has
  no `subs/<apex>/<apex>-live.json` is logged `not-performed` under step 3 with reason
  "no subs/<apex>/<apex>-live.json: subdomain-orchestrator has not been run for it" and named in
  section 07.
- **Mode B - collect.** No such file exists. Steps 4-8 run once per in-scope apex, step 14 runs
  on their result. Apexes that are not confirmed owned / in scope (LIKELY, PARKED, UNRELATED) are
  not swept: each is logged `not-performed` with reason "scope not confirmed for <apex>".

Ledger: `--step "1 scope and mode" --tool file-check --outputs <the live.json files found>
--count <number found>` (count 0 = Mode B).

## Step 2 - Prerequisites and auto-install

Run every check of the Prerequisites table that applies to the mode; on a failed check run the
Auto-install command for the OS, then the check again. One ledger entry per need
(`--step "2 prereq python"`, `"2 prereq browser"`, and in Mode B `"2 prereq go"`,
`"2 prereq subfinder"`, `"2 prereq dnsx"`, `"2 prereq httpx"`, `"2 prereq curl"`), each `done`,
`done-after-install` (with `--install`) or `not-performed` (with `--reason` and `--install`).
A need that stays missing never stops the run: the step that uses it is logged the same way when
it is reached.

## Step 3 - Evidence inventory

Runs in both modes. Check each input below and write one ledger entry per row
(`--step "3 evidence <name>"`, `--tool file-check`): `done` with `--outputs` and `--count`
(files or lines) when it exists, `not-performed` with reason "<path> does not exist" when it does
not. A missing input is never invented; the report section that would use it says it is missing.

| Input (package location) | What it holds |
|---|---|
| `subs/<apex>/<apex>-live.json` (subdomain-prober via subdomain-orchestrator, one per apex) | **primary source in Mode A**, httpx JSON lines: url, input, status_code, title, tech, webserver, IPs, cname, tls. subdomain-prober always runs httpx with `-cname` / `-tls-grab`, so these fields are expected; if a file has no `cname` / `tls` anyway (older run, probe failure), themes 13.1 and 13.7 and the CNAME part of step 17 are logged `not-performed` ("no cname / tls field in <file>") and the report says they could not be built, never "none found" |
| `subs/<apex>/<apex>-live.txt`, `<apex>-live-clean.txt` | bare live URLs (cross-check of the live-host count) |
| `subs/<apex>/<apex>-all-subdomains.txt` (subdomain-orchestrator merge) | every enumerated name, probed or not (funnel top) |
| `subs/<apex>/<apex>-interesting.txt`, `<apex>-auth-required.txt`, `<apex>-enum-report.txt` | prober triage lists and the orchestrator's per-apex report (per-phase counts, failed phases): leads and coverage notes |
| `apex/apexes-all-owned.txt` (apex-discovery consolidation) | the in-scope apex list (OWNED verdicts); `apex/attribution.md` explains why each is owned |
| `acq/` (recon-acquisition-search: `<target>-acquisitions.json`, `apexes-owned.txt`) | acquired entities and their domains (attribution for acquisition apexes) |
| `revwhois/` (reverse-whois-recon: `attribution.md`, `apexes-owned.txt`) | registrant-based ownership attribution |
| `certs/` (cert-recon: `cert-hostnames.txt`, `attribution.md`, `apexes-owned.txt`) | TLS-certificate hostnames and attribution |
| `asn/` (asn-recon: `<slug>-asns.json`, `cidrs.txt`, `cidrs-v6.txt`) | owned ASNs and IP space (network attribution) |
| `tenant/` (recon-tenant-domains: `<domain>-tenant-domains.json`, `apexes-owned.txt`) | Microsoft 365 / Entra tenant sibling domains |
| `screens/` | screenshots: reference by **relative path** only, never inline them |
| `findings/*.finding.json` | exposure observations already recorded (severity + status) |
| `SUMMARY.md` | headline numbers to reconcile against in step 10, never copied blindly |
| `run-ledger.jsonl`, `AUDIT.md`, `audit.json` | what ran, failed or was not performed across the engagement (step 21) |

Apex verdicts follow the package labels OWNED / LIKELY / PARKED / UNRELATED: only OWNED apexes
are in scope for the report; LIKELY ones are listed in section 07 as unconfirmed (step 18).

## Steps 4-8 - Collect (Mode B, passive sweep)

Pipeline: subfinder provider-key check -> `subfinder -all` + crt.sh CT -> `dnsx` (explicit
resolvers) -> `httpx` (status, title, tech, IP, CNAME, web server, TLS grab, follow redirects).
Seconds to about a minute per apex. All five parts run on every call; none can be switched off.

Run it once per in-scope apex, each into its own subfolder `<outdir>/<apex>/` (default
`recon/<project>/asm/<apex>/`). Primary form (any OS):

```bash
# Linux / macOS / Windows (Python 3, from the skill folder); httpx = $HTTPX_BIN if set
python3 scripts/asm_collect.py -d <apex> -o <outdir>/<apex>
# parameters: --bin-dir <dir>  --httpx <path>  --resolvers 1.1.1.1,8.8.8.8  --timeout 8
```

Fallback form, used when the Python form cannot run or errors (both attempts are logged):

```powershell
# Windows PowerShell (macOS/Linux with PowerShell 7: pwsh -File ...); httpx = $env:HTTPX_BIN if set
powershell -ExecutionPolicy Bypass -File scripts/asm-collect.ps1 -Domain <apex> -OutDir <outdir>/<apex>
# parameters: -BinDir <dir>  -HttpxPath <path>  -Resolvers "1.1.1.1,8.8.8.8"  -Timeout 8
```

Outputs in `<outdir>/<apex>/`: `subs.txt` (unique candidate names), `resolved.txt` (names that
resolve), `httpx.jsonl` (one JSON object per probed URL), `collect-status.json`. Both scripts
feed the tools an empty stdin (otherwise dnsx/httpx hang under a non-interactive runner), write
BOM-free files and never abort on a missing or failing source: they record it and go on with
what they have.

`collect-status.json` holds `status`, `count`, `reason` and `outputs` for each of
`subfinder-provider-keys`, `subfinder`, `crt.sh`, `dnsx`, `httpx`. Copy each into the ledger,
per apex, and send the one-line NOT PERFORMED message for every entry that is not `done`:

| Checklist step | `--step` | `--tool` | What a non-`done` status means |
|---|---|---|---|
| 4 | `4 subfinder provider keys` | `provider-config.yaml` | no API keys configured: keyed sources not queried; tell the user how to add keys (Prerequisites) |
| 5 | `5 subfinder` | `subfinder` | binary missing after the install attempt, or it exited with an error and no names |
| 6 | `6 crt.sh` | `crt.sh` | the query failed 3 times (service down / timeout); CT names missing |
| 7 | `7 dnsx` | `dnsx` | binary missing or errored; httpx probed `subs.txt` directly, no "resolved" count |
| 8 | `8 httpx` | `httpx` | binary missing or errored, or dnsx resolved 0 names (then `not-performed`, reason says so) |

A tool reported missing here: run its Auto-install command (`scripts/pd_install.py <tool>
--tools-dir recon/<project>/.tools`), then run the collector for that apex again; the second
result is what goes into the ledger (`done-after-install`, with `--install`).

**Not part of this skill** (they belong to the subdomain-* skills of funnel step 4): subdomain
brute force, permutation, `ffuf` content discovery, `nuclei`, screenshotting. Section 07 states
that they were not run by this skill.

## Step 9 - Stats (numbers must reconcile)

httpx probes several schemes and ports per host, so **rows != hosts**. The report's basis is
**one asset row per unique hostname**. Compute the numbers offline:

```bash
# Mode A, package layout (every apex at once)
python3 scripts/asm_stats.py --httpx "recon/<project>/subs/*/*-live.json" \
  --subs "recon/<project>/subs/*/*-all-subdomains.txt" \
  --apex-file recon/<project>/apex/apexes-all-owned.txt --json <outdir>/asm-stats.json
# Mode B
python3 scripts/asm_stats.py --httpx "<outdir>/*/httpx.jsonl" --subs "<outdir>/*/subs.txt" \
  --apex <apex> --json <outdir>/asm-stats.json
```

(Windows: `python` instead of `python3`; PowerShell line continuation is a backtick, or put it
on one line. The script expands the quoted wildcards itself, so the same arguments work in
PowerShell and cmd; explicit file lists work too. `--apex` is repeatable and combines with
`--apex-file`; in Mode B pass `--apex-file` as well when `apex/apexes-all-owned.txt` exists. A
file argument that does not exist is reported on stderr and ignored: log that under step 3 or 9.)
It prints the headline numbers, the per-host status distribution, hosts with TLS issue flags, and
the top technologies and web servers (for the technology and infrastructure picture).
`asm-stats.json` also holds the deduped per-host records (url, all URLs, status, title,
webserver, IPs, tech, cname, tls) to build the table from.

Ledger: `--step "9 stats" --tool asm_stats.py --outputs <outdir>/asm-stats.json
--count <live_hosts_unique>`. Zero live hosts is `done` with `--count 0`; the report is still
built and says the surface is empty and why (see the ledger).

Stat definitions:

- **Apex domains** - distinct registrable apexes in scope (OWNED; `apex/apexes-all-owned.txt`
  in the package layout).
- **Subdomains** - unique enumerated names (`<apex>-all-subdomains.txt` / `subs.txt`).
- **Live hosts** - unique hostnames in the httpx output (`live_hosts_unique`). This MUST equal
  the number of asset-table rows. The raw `httpx_rows` count goes into section 07.
- **Unique IPs** - distinct IPs (`a[]`, `host_ip`, or older httpx's IP-valued `host`).
- **Technologies** - distinct entries across all `tech[]`.
- **Observations** - the number of cards written in steps 13 and 15.

Per-host fields: `url`/`input` (hostname), `status_code`, `title`, `tech[]`, IP (`host_ip` /
`a[0]`), `cname[]`, `webserver`, `tls` (`expired`, `self_signed`, `mismatched`, `not_after`).

## Step 10 - Reconcile against existing summaries

Compare `asm-stats.json` with `recon/<project>/SUMMARY.md` and with every
`subs/<apex>/<apex>-enum-report.txt` (subdomain and live-host counts, failed phases). Trust the
raw evidence; write every discrepancy and every failed phase the enum reports name into
`<outdir>/asm-analysis.md` under `## 10 reconcile` for section 07. Ledger:
`--step "10 reconcile" --tool compare --outputs <outdir>/asm-analysis.md --count <discrepancies>`;
when neither file exists: `not-performed`, reason "no SUMMARY.md and no *-enum-report.txt".

## Steps 11-20 - Analyze into ASM content

The httpx JSON is raw data; the report is the **analysis** of it. Read every host and reason
about it; grep finds candidates, you judge them. Every step below writes its result into the
working file `<outdir>/asm-analysis.md` under a heading `## <step number> <name>` (the HTML is
built from that file) and gets its own ledger entry with `--tool analysis`,
`--outputs <outdir>/asm-analysis.md` and `--count <items>`.

### Step 11 - Discovery funnel and status distribution
Apexes -> names enumerated -> names resolved (Mode B, from `resolved.txt`) -> hosts verified
live. Explain the drop-off honestly (a large gap is normal: stale CT entries, internal-only
names, wildcard noise). Give the per-host status distribution with one interpretive sentence (a
wall of 403s usually means an edge/WAF, not hundreds of protected applications). Both go into
section 07 on every run. Ledger: `--step "11 funnel and status distribution"`.

### Step 12 - Surface categories
Tag every live host with one category: **prod**, **non-prod** (dev/staging/uat/qa/test/pre/
sandbox), **auth** (SSO/login/admin/VPN portals), **api** (API and machine endpoints),
**internal** (internal-style hosts exposed publicly), **parked** (parked, redirect-only or dead).
Ledger: `--step "12 surface categories" --count <hosts tagged>` (must equal `live_hosts_unique`).

### Step 13 - Exposure observations (NOT findings): all 8 themes
Judge **every** theme on every run, over every host. Each theme gets its own ledger entry
(`--step "13.1 takeover candidates"` ... `"13.8 surface sprawl"`, `--count <affected hosts>`):

- affected hosts found -> write an observation card; `done` with the count;
- judged, nothing affected -> no card (never pad); `done` with `--count 0`, and section 07 lists
  the theme as "checked, nothing observed";
- the evidence lacks the field the theme needs (13.1 needs `cname`, 13.7 needs `tls`) ->
  `not-performed` with reason "no <field> field in <file>"; section 07 says the theme could not
  be evaluated.

1. **Subdomain-takeover candidates** - `cname` points at a third-party platform but the host
   returns 404 / `NoSuchBucket` / a vendor "not found" page. List host -> CNAME target. Label
   them *candidates to verify*. Rank first when present.
2. **Non-production exposure** - non-prod hosts serving on the public internet.
3. **Authentication / admin portals exposed** - auth hosts and 401/403-gated apps
   (credential-stuffing surface).
4. **Sensitive / internal-looking surface** - `api`/`internal`/`git`/`jenkins`/`grafana`/
   `kibana`/`status`/`mail`/`jira` hosts; 5xx hosts leaking stack info.
5. **Legacy / EOL technology** - named versions in fingerprints that map to public advisories.
6. **Technology & version disclosure** - server/framework banners and component versions.
7. **TLS / certificate issues** - expired, self-signed, hostname-mismatched or broken TLS (from
   the httpx `tls` object and `hosts_with_tls_issue_flags`). Always flag these; cert-broken hosts
   are a priority lead class. Step 14 confirms them.
8. **Surface sprawl** - very large name counts, parked/default-page hosts, wildcard sprawl.

**Exposure-level rubric** (exposure triage, not CVSS):
- **High** - likely actionable from outside: live takeover candidate, exposed internal
  admin/CI/monitoring panel, clearly EOL internet-facing service.
- **Medium** - materially widens the surface: reachable non-prod, dated client-side libraries
  on owned hosts, broad auth-portal exposure.
- **Low** - minor: isolated version disclosure, a single expected gated login.
- **Informational** - context with no direct exposure (vendor notes, regional splits).

Each card: **what** was observed, **why** it matters (1-2 sentences), **affected assets**, a
one-line **hardening recommendation**.

### Step 14 - TLS confirmation with curl
Mode B: for **every** host in `hosts_with_tls_issue_flags` of `asm-stats.json`, one request, the
output saved as evidence:

```bash
mkdir -p <outdir>/tls-confirm
curl -kvI --max-time 20 "https://<host>" > "<outdir>/tls-confirm/<host>.txt" 2>&1
```

```powershell
New-Item -ItemType Directory -Force -Path <outdir>/tls-confirm | Out-Null
cmd /c "curl.exe -kvI --max-time 20 https://<host> > <outdir>\tls-confirm\<host>.txt 2>&1"
```

Use the certificate lines (subject, issuer, expire date, verify result) in the 13.7 card. Ledger:
`--step "14 tls confirm" --tool curl --outputs <outdir>/tls-confirm --count <hosts confirmed>`.
Conditions that hold it back, each logged `not-performed` with that reason: "Mode A: no traffic
to the target (recorded tls evidence only)"; "no TLS-flagged host in asm-stats.json"; curl missing
after the install attempt.

### Step 15 - Finding sidecars
Every `recon/<project>/findings/*.finding.json` becomes an observation card at its recorded
severity mapped to the exposure level above, labelled with its recorded `status` wording.
Ledger: `--step "15 finding sidecars" --count <cards>`; no such file: `not-performed`, reason
"no findings/*.finding.json".

### Step 16 - Asset inventory
Every unique live host is one row: host, status pill (code family), IP, title, then tags:
the category tag first, then technology tags. Include **every** host; never sample or top-N.
If a host answered on several URLs, use the preferred one (https, 2xx) and mention extra
ports/schemes in the title cell. Ledger: `--step "16 asset inventory" --count <rows>` (must equal
`live_hosts_unique`).

### Step 17 - Third-party / vendor footprint
From `cname[]` and `tech[]`, list each third-party platform (CDN/WAF, object storage, SaaS,
email senders, analytics): vendor, service, fronted hosts, ASM note (takeover candidate,
subprocessor, auth surface, healthy edge). Note vendors excluded from testing by scope.
Summarize the technology and infrastructure picture in the vendor note: web server / tech
breakdown (`top_technologies`, `webserver_distribution`) and hosting or CDN concentration. When
the evidence has no `cname` field, build the table from `tech[]` and `webserver` alone and say
so in the vendor note. Ledger: `--step "17 vendor footprint" --count <vendor rows>`.

### Step 18 - Attribution notes
State why each apex / asset group is in scope, from every source that exists: acquisition
(`acq/`), certificate transparency (`certs/`), ASN (`asn/`), reverse WHOIS (`revwhois/`), tenant
(`tenant/`) and `apex/attribution.md`. A short version goes in the vendor note, the full list in
section 07, together with every LIKELY apex marked "unconfirmed, not in scope". One ledger entry
per source (`--step "18 attribution acq"`, `"18 attribution certs"`, `"18 attribution asn"`,
`"18 attribution revwhois"`, `"18 attribution tenant"`, `"18 attribution apex"`); a source whose
folder step 3 found missing is `not-performed` with reason "<folder> does not exist".

### Step 19 - Recommendations (P1-P4)
Consolidate the card fixes into one ranked client-facing list, each item tied to its
observation(s). P1 urgent (e.g. verify dangling CNAMEs), P2 high, P3 medium, P4 hygiene.
Ledger: `--step "19 recommendations" --count <items>`.

### Step 20 - Where to look first
After the P-items, add a reasoned tester-facing shortlist of 3-7 hosts / groups for whoever runs
the next phase, e.g. takeover candidates, non-prod apps, cert-broken hosts, odd 5xx hosts. This
is what makes the report useful rather than decorative. With fewer than 3 live hosts, list the
ones there are. Ledger: `--step "20 where to look first" --count <items>`; zero live hosts:
`not-performed`, reason "0 live hosts".

## Step 21 - Run coverage

The report must tell its reader what it does **not** cover. Build the section from the
engagement's ledger (all skills, all targets, not only this skill):

```bash
python3 scripts/run_coverage.py --project-dir recon/<project> --outdir <outdir>
```

It reads `recon/<project>/run-ledger.jsonl` and, when present, `recon/<project>/audit.json` or
`recon/<project>/AUDIT.md`, and writes:

- `<outdir>/run-coverage.html` - the "08 Run Coverage" section: one row per tool / technique
  whose final ledger status is `failed` or `not-performed` (skill, target, step, tool, status,
  reason, install attempt), then every FAILED / NOT PERFORMED / NO EVIDENCE item of the audit.
  When the same skill + target + step + tool was logged more than once the last entry counts.
- `<outdir>/run-coverage.md` - the "Performed / Not performed" table for step 26.
- `<outdir>/run-coverage.json` - the same data.

If `run-ledger.jsonl` is missing, the section says so explicitly ("Run ledger not found ...
coverage is unverified"); if no audit file exists, it says that too. Never write the rows by
hand and never drop the section. Ledger: `--step "21 run coverage" --tool run_coverage.py
--outputs <outdir>/run-coverage.html --count <failed + not-performed rows>`.

## Report specification

Produce these sections in order. If a section's data does not exist, say so briefly in it
rather than dropping it.

| # | Section | Required content | Source |
|---|---|---|---|
| - | Masthead | Eyebrow `Attack Surface Report · <year>`, title, one-sentence subtitle | static |
| - | Scope cover | 4 cells: Organization, Scope (apexes + "external"), Assessment Date, Method (`Passive ASM - non-intrusive` in Mode B, `Report from existing recon evidence` in Mode A) | step 1 |
| 01 | Executive Summary | 2-3 short paragraphs: surface size with headline numbers, the 1-3 headline exposures, an honest posture verdict (good / mixed / weak), and one sentence giving the number of failed / not-performed items with a pointer to section 08 | steps 9, 11-13, 21 |
| 02 | Surface at a Glance | The six stat cards of step 9 (Apex Domains, Subdomains, Live Hosts, Unique IPs, Technologies, Observations) | step 9 |
| 03 | Exposure Observations | Cards, highest exposure first | steps 13-15 |
| 04 | Live Asset Inventory | Every unique live host | step 16 |
| 05 | Third-Party & Vendor Footprint | Framing sentence + vendor table | steps 17-18 |
| 06 | Prioritized Recommendations | P1-P4 items, then the "where to look first" items | steps 19-20 |
| 07 | Methodology & Coverage | Mode and why (the file check); techniques run, or "report built from existing evidence, no new traffic"; what this skill does not run; funnel + status distribution; themes checked with nothing observed and themes that could not be evaluated; attribution evidence and LIKELY apexes; raw httpx rows vs unique hosts; failed sources; discrepancies with any summary; snapshot date | steps 1, 10, 11, 13, 18 |
| 08 | Run Coverage | Every tool / technique of the whole engagement that failed or was not performed, with its reason; or the explicit "ledger not found" statement | step 21 |
| - | Footer | `<Org> - Attack Surface Report - Confidential` + analyst credit | static |

## Step 22 - Build the HTML

Read `assets/asm-template.html` (do not edit it; substitute in memory) and fill every
placeholder, copying component markup verbatim from `references/asm-components.html`.

| Placeholder | Value |
|---|---|
| `{{PAGE_TITLE}}` | `<Org> &mdash; Attack Surface Report` |
| `{{REPORT_YEAR}}` | current year |
| `{{REPORT_TITLE}}` | e.g. `External Attack Surface &mdash; <Org>` |
| `{{COVER_SUBTITLE}}` | one-sentence scope summary (apexes, date, method) |
| `{{META_GRID_CELLS}}` | 4 `arc-meta-cell`s |
| `{{EXEC_SUMMARY}}` | section 01, 2-3 `<p>` |
| `{{STAT_CARDS}}` | section 02, one `asm-stat` per metric (vary `accent-magenta` / `accent-indigo`) |
| `{{OBSERVATIONS}}` | section 03, `asm-obs` cards; with no card at all, one `<p>` saying no exposure was observed and pointing to sections 07 and 08 |
| `{{ASSET_ROWS}}` | section 04, one `<tr>` per unique live host |
| `{{VENDOR_NOTE}}` | section 05 framing sentence (plus brief attribution) |
| `{{VENDOR_ROWS}}` | section 05, one `<tr>` per platform |
| `{{RECOMMENDATIONS}}` | section 06, `<li>` items with `prio-p1`..`prio-p4` pills; "where to look first" items follow as `<li>` with no pill but the same `rec-body` wrapper and a bold lead-in (example in the components file) |
| `{{METHODOLOGY}}` | section 07 text / `<br>` lines, **then the whole content of `<outdir>/run-coverage.html` appended verbatim at the very end** (section 08) |
| `{{FOOTER_TITLE}}` | e.g. `<Org> &mdash; Attack Surface Report &mdash; Confidential` |
| `{{FOOTER_CREDIT}}` | the analyst name / team given in the request, else the value of env var `ASM_ANALYST`, else `{{ORG_NAME}}`; then the date. Do not wait for an answer |

**Section 08 has no placeholder of its own and the template is not edited for it.** The
`run-coverage.html` block starts with `<!-- RUN-COVERAGE:BEGIN -->`, closes the section-07
method box and section, opens `08 Run Coverage` with existing components (`asm-section`,
`asm-vendor-note`, `asm-vendor` table, `pill`, `asm-method`) and ends inside an open
`asm-method` box with `<!-- RUN-COVERAGE:END -->`; the template's own closing tags right after
`{{METHODOLOGY}}` close it. Keep both markers: step 25 replaces what is between them.

Status pills: `pill-2xx` / `pill-3xx` / `pill-4xx` / `pill-5xx` / `pill-other`. Observation
`<article>` class and `badge-*` must agree (`high` / `medium` / `low` / `info`). HTML-escape
host titles and any other evidence text (`&`, `<`, `>`).

Write `<outdir>/asm-<target>-<date>.html` with the file-writing tool as **UTF-8**. Do not build
it through a Windows PowerShell 5.1 here-string or `Set-Content` without `-Encoding utf8`: that
produces mojibake such as `â€"`. Use `&mdash;` or a plain hyphen instead of raw em-dash bytes,
and use hyphens or restructured sentences in the prose itself. Screenshots found in step 3 are
referenced with paths relative to the HTML file.

Ledger: `--step "22 build html" --tool template --outputs <outdir>/asm-<target>-<date>.html
--count <asset rows>`.

## Step 23 - Quality checks (all 9, every run)

Run every check; one ledger entry each (`--step "23.<n> <name>"`, `--tool check`,
`--outputs <the html>`): `done` when it passes. A check that fails: fix the HTML and run it
again; if it cannot be fixed, log it `failed` with the reason, tell the user, continue.

1. **23.1 placeholders** - no `{{` or `}}` remains; no `__MASCOT__`-style token remains.
2. **23.2 brand string** - a case-insensitive search for `armada` over the output finds nothing
   (`grep -i armada <file>` or `Select-String -Pattern armada -LiteralPath <file>`).
3. **23.3 masthead and footer** - eyebrow reads "Attack Surface Report"; masthead logos and
   footer are present.
4. **23.4 counts** - Live-host stat == asset-table rows == `live_hosts_unique`; section 07
   states the basis.
5. **23.5 observations** - every card has an exposure badge, affected assets and a
   recommendation, and no CVSS, exploitation or proof-of-exploit.
6. **23.6 mode rule** - Mode A: no network request was sent to the target. Mode B: every source
   that failed or was not performed is named in section 07.
7. **23.7 offline** - the HTML opens offline (inline CSS, no external fetches) and prints
   cleanly.
8. **23.8 run coverage** - the "08 Run Coverage" section is present with both `RUN-COVERAGE`
   markers, and its rows match the failed / not-performed entries of
   `<outdir>/run-coverage.json` (or it carries the "Run ledger not found" statement).
9. **23.9 PDF** - run after step 24: the script reported `PDF written`, the file exists and is
   non-trivial in size (tens of KB or more).

## Step 24 - PDF

Primary form (any OS):

```bash
python3 scripts/html_to_pdf.py <outdir>/asm-<target>-<date>.html            # -o <pdf>  --browser <path>
```

Fallback form on Windows, used when the Python form fails (both attempts are logged):

```powershell
# Windows PowerShell 5.1
powershell -ExecutionPolicy Bypass -File scripts/html-to-pdf.ps1 -Html <outdir>/asm-<target>-<date>.html
```

On macOS/Linux the fallback is `pwsh -File scripts/html-to-pdf.ps1 ... -Browser <path>` (there is
no `powershell` command, and the script only knows the Windows Edge/Chrome install paths).

Browser lookup: `--browser` / `-Browser`, env var `CHROME_PATH`, Chrome/Chromium/Edge/Brave on
PATH, then standard install paths for the OS. Uses `--headless=new --no-pdf-header-footer` and
the template's print CSS. Output defaults to the same name with `.pdf`.

**No browser found** (`No Chrome/Chromium/Edge found`): install one without asking, then run the
script again:

- Windows: Edge is built in; when `msedge.exe` is absent,
  `winget install -e --id Google.Chrome --silent --accept-source-agreements --accept-package-agreements`
- macOS: `brew install --cask chromium`
- Linux: `sudo -n apt-get install -y chromium` (or `chromium-browser`), else
  `sudo -n snap install chromium`

Ledger: `--step "24 pdf" --tool html_to_pdf.py --outputs <outdir>/asm-<target>-<date>.pdf`
with `done` or `done-after-install` (`--install "<cmd> -> ok"`). Still no browser, or the render
fails in both forms: `not-performed` / `failed` with the reason and the install attempt, the
one-line NOT PERFORMED message, and the run continues (the HTML prints to PDF from any browser).

## Step 25 - Run coverage refresh

Steps 22-24 added ledger entries after the section was built. Bring the report in line:

```bash
python3 scripts/run_coverage.py --project-dir recon/<project> --outdir <outdir> \
    --update-html <outdir>/asm-<target>-<date>.html
```

It rewrites `run-coverage.*` and replaces the block between the `RUN-COVERAGE` markers in the
HTML. When it prints `report section: changed`, run step 24 again so the PDF matches (when the
PDF step itself is what failed, there is no PDF to refresh). Exit code 2 means the markers are
missing: rebuild the HTML (step 22). Ledger: `--step "25 run coverage refresh"
--tool run_coverage.py --outputs <the html> --count <failed + not-performed rows>`.

## Step 26 - Final report (in chat)

Give the user:

- the full path of the HTML and of the PDF (or the NOT PERFORMED line for the PDF);
- the mode and why (which `-live.json` files were found, or that none were);
- the headline numbers (apexes, subdomains, live hosts, unique IPs, technologies, observations)
  and the top observations and "where to look first" items;
- the table **Performed / Not performed**, taken from the ledger via `<outdir>/run-coverage.md`:
  every step, tool and technique of this skill with its status, count, reason and install
  attempt, followed by every failed / not-performed entry of the whole engagement and the audit
  items:

  | Step | Tool / technique | Target | Status | Count | Reason | Install attempt |
  |---|---|---|---|---|---|---|
  | 5 subfinder | subfinder | <apex> | done | 412 | | |
  | 6 crt.sh | crt.sh | <apex> | failed | 0 | crt.sh query failed after 3 attempts: HTTP 502 | |
  | 24 pdf | html_to_pdf.py | <org> | not-performed | | no Chromium-based browser | `sudo -n apt-get install -y chromium` -> sudo needs a password |

Ledger: `--step "26 final report" --tool chat --outputs <outdir>/run-coverage.md`.

## Step 27 - Ledger check

Open `recon/<project>/run-ledger.jsonl` and confirm that every checklist step 1-26 and every
tool, source, theme (13.1-13.8), attribution source (18) and quality check (23.1-23.9) above has
an entry for this run with `--skill asm-report`, per apex where the step is per apex. Add any
missing entry now with its true status. If that adds a `failed` / `not-performed` entry, run
step 25 again. Then report all failed / not-performed entries to the user, one line each
(`NOT PERFORMED: asm-report / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`), or
state that there are none. Ledger: `--step "27 ledger check" --tool ledger --count <entries of
this skill>`.

## Maintenance - re-baking the template

Not a run step: only when the report design itself is changed. Edit only
`assets/asm-skeleton.html`, then rebuild the template and confirm that all 15
`{{PLACEHOLDER}}` markers are still present:

```bash
python3 scripts/rebake_template.py          # another assets folder: --assets <dir>
```

PowerShell equivalent (from the skill folder):

```powershell
$dir = (Resolve-Path assets).Path
$tpl = [IO.File]::ReadAllText((Join-Path $dir "asm-skeleton.html"))
[IO.File]::WriteAllText((Join-Path $dir "asm-template.html"), $tpl, (New-Object System.Text.UTF8Encoding($false)))
```
