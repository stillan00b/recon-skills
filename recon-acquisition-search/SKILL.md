---
name: recon-acquisition-search
description: >-
  Recon funnel step 1, run first. Build a target organization's corporate
  family (acquisitions, mergers, subsidiaries, rebrands, JVs flagged,
  divestitures) and find each entity's own former domain; output
  JSON (name, old domain, verified date, source, relationship, verdict, scope)
  plus recon/<project>/acq/apexes-owned.txt for apex-discovery to consolidate.
  Entity-first: model knowledge, SEC Exhibit 21 diffs, GLEIF, Wikidata, M&A
  databases, press and tagline searches, a CAIDA AS Rank pivot, ownership
  validation (dnsx, httpx, tlsx, crt.sh, favicon, analytics-ID, GitHub, RDAP,
  MX/NS). Every step is mandatory, self-installing and ledger-logged.
  Use for authorized recon, bug bounty scope expansion and attack-surface
  mapping whenever the user asks for a target's acquisitions, subsidiaries it
  bought, M&A history or acquired companies' domains, or says "acquisition
  recon" / "recon acquisitions for X", even if they don't name this skill.
---

## Checklist

Work through these in order; tick each one off as you go.

- [ ] 1. Prerequisites and auto-install: check `python`, web search/fetch, `curl`, Go, `dnsx`, ProjectDiscovery `httpx` (`$HTTPX_BIN`), `tlsx`, `uncover`, `analyticsrelationships`, `enumerepo`, `whois`, and the env vars `SHODAN_API_KEY` and `GITHUB_TOKEN`; install whatever is missing; one ledger entry per tool and per key
- [ ] 2. Set `<project>` (default: the target's slug), create `<outdir>` (default `recon/<project>/acq`) and `<outdir>/evidence/`; write `<outdir>/scope-notes.md` (the program's scope text, or the line "no scope text supplied")
- [ ] 3. Resolve the target to its legal parent entity (ambiguous name: apply the conservative rule, log the alternatives); record ticker/CIK, LEI and Wikidata Q-ID
- [ ] 4. Model-knowledge pass: write every acquisition/subsidiary/rebrand you already know, with domain and date, to `<outdir>/evidence/04-model-knowledge.json`
- [ ] 5. SEC EDGAR: Exhibit 21 year-over-year diff, 8-K Item 2.01, S-4 / SC 13D/G / DEF 14A
- [ ] 6. GLEIF: LEI record and `direct-children`
- [ ] 7. Company registries: the parent's home-jurisdiction registry and OpenCorporates (previous names, group structure)
- [ ] 8. Wikidata SPARQL (`P355`/`P199`/`P749` transitively, with `P856`)
- [ ] 9. Wikipedia "List of mergers and acquisitions by <target>" and the infobox `subsidiaries` field (follow the citations)
- [ ] 10. M&A databases: Crunchbase acquisitions list and Tracxn, plus the CB Insights / PitchBook public pages
- [ ] 11. The target's own newsroom, investor-relations and "Our brands / Our companies" pages
- [ ] 12. Press and web searches: every acquisition, tagline, divestiture, LinkedIn and trade-press query pattern
- [ ] 13. CAIDA AS Rank pivot with `scripts/asrank.py` (save `<outdir>/asrank.json`); research every unfamiliar AS name; record all target ASNs
- [ ] 14. Entity -> domain hop for every entity: Wikidata `P856`, acquisition press release, LinkedIn / Crunchbase / Wikipedia infobox, Wayback Machine; ccTLD homes, legacy domains, redirects; public-suffix aware; never invent a domain
- [ ] 15. crt.sh organization search (`?O=<Full Legal Name>`) for every entity
- [ ] 16. Build `candidates.txt` / `candidates-probe.txt` / `candidates-not-probed.txt`, then DNS probing with `dnsx` (A, CNAME, MX, NS)
- [ ] 17. HTTP probing with ProjectDiscovery `httpx` (`$HTTPX_BIN`): status, title, redirect location, favicon hash, TLS grab
- [ ] 18. TLS SAN / CN / subject-organization pivot with `tlsx`
- [ ] 19. Favicon-hash pivot with `uncover` (Shodan, `SHODAN_API_KEY`)
- [ ] 20. Analytics-ID pivot with `analyticsrelationships` (GA / GTM / AdSense IDs)
- [ ] 21. GitHub org footprint with `enumerepo` (`GITHUB_TOKEN`)
- [ ] 22. WHOIS / RDAP registrant lookup for every candidate apex; fill `pivots-registrant.txt`
- [ ] 23. MX / NS comparison of every candidate against the parent apex
- [ ] 24. Second round: run steps 14-23 again for the apexes the pivots added (two rounds maximum)
- [ ] 25. Assign verdict OWNED / LIKELY / PARKED / UNRELATED to every apex (flag weak LIKELYs `low_confidence`)
- [ ] 26. Timeline and divestiture check, then bucket each apex IN SCOPE / GRACE PERIOD / NEEDS CLARIFICATION / OUT OF SCOPE / UNVERIFIED
- [ ] 27. Write `<outdir>/<target>-acquisitions.json`, `apexes-owned.txt` (OWNED only, sorted unique, ASCII, no BOM), `apexes-review.txt`, `divested.txt`, `pivots-registrant.txt`, `REPORT.md` (with the "Performed / Not performed" table)
- [ ] 28. Print the JSON, the "Performed / Not performed" table and a 2-3 line summary naming the single highest-value next target; hand off to `apex-discovery` (step 2 of the funnel)
- [ ] 29. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every checklist step, source, tool and pivot above is performed on every run. There is no reduced mode.
- A missing or broken tool is installed without asking (commands in Prerequisites, column "Auto-install"), its version check is re-run, and the step is retried.
- If it still fails (install failed, key env var not set, service down, step errored), the run does not stop: write a ledger entry with status `not-performed` or `failed` and the concrete reason and install attempt, tell the user at once in one line, and continue with the next step:
  `NOT PERFORMED: recon-acquisition-search / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`
- A step is only conditional on an objective input fact stated in that step (e.g. "target has no SEC CIK", "round 1 added 0 new apexes"); when the condition blocks it, log `not-performed` with that reason.
- Ledger: one entry per checklist step and one per tool / source / technique inside a step, per target. `--step` starts with the checklist number. `done` requires the output file to exist (pass `--outputs` and `--count`); a tool that ran and found nothing is `done` with `--count 0`. Template (`python3`, `python` or `py -3`):
  ```
  python <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill recon-acquisition-search \
      --target "<org-or-apex>" --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  It appends to `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md`.
- Nothing waits for an answer from the user: where a human call is needed, apply the conservative rule the step states and log what was left out.
- The only stop conditions: no target given, or the engagement is not authorized / the target is not in scope.
- Scope safety: hosts are contacted directly (steps 17, 18, 20) only for apexes in `candidates-probe.txt`; every other candidate is logged `not-performed` with reason `scope not confirmed for <apex>` and the run continues.

# Recon: Acquisition Search

Given a target organization, find the companies it owns or absorbed and the
domain each one ran on **when it was independent**. Programs with expanded scope
("any asset owned by the target") pay for what nobody else looks at: an acquired
company's legacy marketing site, forgotten Jira or pre-acquisition SSO is usually
weaker than the parent's hardened core, and it does not share the parent's name.

Tesla is `tesla.com`. Tesla is *also* Wiferion, Cylon, DeepScale, Maxwell
Technologies, Perbix, Grohmann, SolarCity, Hibar Systems. Those apexes look
nothing like `tesla*`.

**The method is entity-first.** Find the *legal entities* the target owns, then
find each entity's domains. Guessing `tesla-*.com` permutations finds nothing;
reading Tesla's 10-K Exhibit 21 finds the subsidiaries. (Brand/TLD variants of
the parent's own name are `apex-discovery`'s job, not this skill's.)

**Place in the funnel:** this is step 1; run it first.

1. `recon-acquisition-search` (this skill): corporate entities bought and their domains.
2. `apex-discovery`: brand/TLD variants, registrar/WHOIS/DNS checks, and the
   consolidation hub that merges every `recon/<project>/*/apexes-owned.txt`
   into `recon/<project>/apex/apexes-all-owned.txt`.
3. Pivots that find more apexes or IP space: `reverse-whois-recon`, `cert-recon`,
   `asn-recon`, `recon-tenant-domains` (then re-run the `apex-discovery` merge).
4. `subdomain-orchestrator` once per owned apex (drives `subdomain-passive`,
   `subdomain-brute`, `subdomain-permutations`, `subdomain-prober`).
5. `asm-report` reads `recon/<project>/`.

**Input:** a company name or its primary domain (e.g. `Tesla` or `tesla.com`).
Only `Company` must be supplied; the other fields are used whenever the user
gives them and are otherwise derived (step 3) or defaulted:

```
Company:         <target>             (legal name or primary domain, e.g. Tesla, Inc.)
Ticker / CIK:    <ticker>             (unlocks SEC Exhibit 21; step 3 looks it up when not given)
Scope statement: "<the program's scope text, verbatim>"
Since:           <year>               (ignore deals before this year)
Project:         <project>            (default: the target's slug, e.g. tesla)
Outdir:          <outdir>             (default: recon/<project>/acq)
```

An explicit `Outdir` from the user always wins over the default. All paths below
are relative to the directory the tester runs recon from (the one that holds
`recon/`). `<skill-dir>` is this skill's folder (quote it if the path has spaces).

**Output:** `<outdir>/<target>-acquisitions.json` (schema below), `REPORT.md`
and plain-text hand-off files, the most important being
`<outdir>/apexes-owned.txt`. `<target>` is a lowercase slug of the company name
(e.g. `tesla`). Raw evidence for every step is kept in `<outdir>/evidence/`.

## Prerequisites

Check each row in step 1. When a check fails, run the Auto-install command for
the OS, re-run the check, and write the ledger entry (`done`,
`done-after-install`, or `not-performed` with `--install "<cmd> -> <result>"`).
`sudo` is only ever used as `sudo -n` (non-interactive); if `sudo -n` fails,
that install attempt failed.

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3.8+ (stdlib only) for `scripts/asrank.py` and `scripts/ledger.py` | `python --version` (also try `python3 --version`, Windows `py -3 --version`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements`. macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`) | Log not-performed with reason, tell the user, continue. Lost: the AS Rank pivot (step 13); append the ledger lines by hand to `recon/<project>/RUN-LOG.md` |
| Web search and page fetch (the agent's own search/fetch tools) | Run one trivial search | None (an agent capability, not an installable tool). Fallback for fetching known URLs: `curl` | Log steps 9-12 and the search parts of 14 not-performed with reason "web search unavailable", tell the user, continue with every step that uses a direct API (5-8, 13, 15-23). Lost: press, Wikipedia, M&A-database and newsroom leads; set `"unverified": true` in the JSON and head `REPORT.md` with `UNVERIFIED` |
| `curl` for direct HTTPS APIs (`sec.gov`, `api.gleif.org`, `query.wikidata.org`, `crt.sh`, `rdap.org`, `web.archive.org`) | `curl --version` (PowerShell 5.1: `curl.exe --version`) | Windows 10+: built in as `curl.exe`; else `winget install -e --id cURL.cURL`. macOS: built in. Linux: `sudo -n apt-get install -y curl` (or dnf / pacman). Fallback: the agent's fetch tool, or `python -c "import urllib.request,sys;sys.stdout.write(urllib.request.urlopen(sys.argv[1]).read().decode())" <url>` | Log the affected source not-performed with reason, tell the user, continue. Lost: that source's entities or domains |
| Go toolchain (installs the tools below) | `go version` | Windows: `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements` (then call `"C:\Program Files\Go\bin\go.exe"` until a new shell picks up PATH). macOS: `brew install go`. Linux: `sudo -n apt-get install -y golang-go` (or dnf / pacman); when `sudo -n` fails: `V=$(curl -s "https://go.dev/VERSION?m=text" \| head -1); mkdir -p "$HOME/.local"; curl -sL "https://go.dev/dl/$V.linux-amd64.tar.gz" \| tar -xz -C "$HOME/.local"; export PATH="$HOME/.local/go/bin:$PATH"` | Download each tool's prebuilt release binary for the OS/arch from its GitHub releases page into `recon/<project>/.tools/` and call it by full path. If that fails too: log not-performed with reason, tell the user, continue. Lost: every Go tool below |
| ProjectDiscovery `dnsx` | `dnsx -version` | All OS: `go install -v github.com/projectdiscovery/dnsx/cmd/dnsx@latest` (binary lands in `$(go env GOPATH)/bin`; call it by full path when that folder is not on PATH). Fallback: release zip from `https://github.com/projectdiscovery/dnsx/releases/latest` into `recon/<project>/.tools/` | Log not-performed with reason, tell the user, continue. Lost: DNS records for steps 16 and 23 (verdicts fall back to source evidence) |
| ProjectDiscovery `httpx` (`$HTTPX_BIN`) | `"${HTTPX_BIN:-httpx}" -version` (PowerShell: `& $httpx -version`, see below); must print a ProjectDiscovery banner | All OS: `go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest`, then set `HTTPX_BIN` to `$(go env GOPATH)/bin/httpx` (`httpx.exe` on Windows). Fallback: release zip from `https://github.com/projectdiscovery/httpx/releases/latest` | Log not-performed with reason, tell the user, continue. Lost: redirect, title, favicon-hash and TLS-org evidence (steps 17, 19) |
| ProjectDiscovery `tlsx` | `tlsx -version` | All OS: `go install -v github.com/projectdiscovery/tlsx/cmd/tlsx@latest`. Fallback: release zip from `https://github.com/projectdiscovery/tlsx/releases/latest` | Log not-performed with reason, tell the user, continue. Lost: SAN / CN / cert-organization pivot (step 18) |
| ProjectDiscovery `uncover` | `uncover -version` | All OS: `go install -v github.com/projectdiscovery/uncover/cmd/uncover@latest`. Fallback: release zip from `https://github.com/projectdiscovery/uncover/releases/latest` | Log not-performed with reason, tell the user, continue. Lost: favicon pivot (step 19) |
| `SHODAN_API_KEY` env var (read by `uncover`) | bash `[ -n "$SHODAN_API_KEY" ]`; PowerShell `[bool]$env:SHODAN_API_KEY` (never print the value) | None (a key cannot be installed). Tell the user: create one at https://account.shodan.io and export it as `SHODAN_API_KEY`; the `http.favicon.hash` filter needs a paid/member plan | Log step 19 not-performed with reason "SHODAN_API_KEY not set", tell the user, continue. Lost: hosts sharing the target's favicon |
| `analyticsrelationships` | `analyticsrelationships -h` | All OS: `go install -v github.com/Josue87/analyticsrelationships@latest`. Fallback: `git clone https://github.com/Josue87/AnalyticsRelationships`, then `go build -o <path>/recon/<project>/.tools/analyticsrelationships .` inside the clone | Log not-performed with reason, tell the user, continue. Lost: domains sharing GA / GTM IDs (step 20) |
| `enumerepo` | `enumerepo -h` | All OS: `go install github.com/trickest/enumerepo@latest`. Fallback: release binary from `https://github.com/trickest/enumerepo/releases/latest` into `recon/<project>/.tools/` | Log not-performed with reason, tell the user, continue. Lost: GitHub org repository list (step 21) |
| `GITHUB_TOKEN` env var (passed to `enumerepo`) | bash `[ -n "$GITHUB_TOKEN" ]`; PowerShell `[bool]$env:GITHUB_TOKEN` (never print the value) | None (a key cannot be installed). Tell the user: create a token with no scopes (public data only) at https://github.com/settings/tokens and export it as `GITHUB_TOKEN` | Log step 21 not-performed with reason "GITHUB_TOKEN not set", tell the user, continue. Lost: GitHub org footprint |
| `whois` CLI (fallback for RDAP in step 22) | bash `command -v whois`; PowerShell `Get-Command whois` | Windows: `winget install -e --id Microsoft.Sysinternals.Whois --accept-source-agreements --accept-package-agreements`. macOS: built in. Linux: `sudo -n apt-get install -y whois` (or dnf / pacman) | Log not-performed with reason, tell the user, continue. Lost: only the fallback for TLDs without RDAP; RDAP is the primary lookup |

**httpx name clash:** the Python `httpx` package installs a CLI also called
`httpx`, which is not ProjectDiscovery's tool. Use `$HTTPX_BIN` when it is set,
otherwise `httpx`; every httpx command below does this:

```bash
"${HTTPX_BIN:-httpx}" -version
```

```powershell
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
& $httpx -version
```

If `-version` does not print a ProjectDiscovery banner, install ProjectDiscovery's
binary (table above) and set `HTTPX_BIN` to its full path.

**curl in PowerShell 5.1:** plain `curl` is an alias of `Invoke-WebRequest`.
Every `curl` command below runs unchanged in PowerShell when written `curl.exe`.

Secrets come from environment variables only (`SHODAN_API_KEY`, `GITHUB_TOKEN`).
Never print their values or paste a token onto a command line when the tool can
read it from the environment.

## Workflow

Each step ends with its ledger entries (names given as `Ledger:`; the number is
the checklist number). Research steps save what they fetched or found to
`<outdir>/evidence/` so `done` entries have an output file to point at.

### 1. Prerequisites and auto-install

Run every check in the Prerequisites table, auto-install what is missing,
re-check. Note which `httpx` binary is ProjectDiscovery's and set `HTTPX_BIN`.

Ledger: one entry per row: `1 python`, `1 web-search`, `1 curl`, `1 go`,
`1 dnsx`, `1 httpx`, `1 tlsx`, `1 uncover`, `1 SHODAN_API_KEY`,
`1 analyticsrelationships`, `1 enumerepo`, `1 GITHUB_TOKEN`, `1 whois`.

### 2. Project, output folder and scope notes

```bash
mkdir -p recon/<project>/acq/evidence        # or the user's explicit <outdir>
```

```powershell
New-Item -ItemType Directory -Force -Path recon/<project>/acq/evidence | Out-Null
```

Always write `<outdir>/scope-notes.md`. With scope text from the tester, record
in the program's own words: does scope cover *acquisitions*? Is there an
**integration grace period** (common: "assets acquired within the last 12/18/24
months are out of scope until integrated")? Any named exclusions? With no scope
text, the file holds the single line `no scope text supplied` and every result
is treated as *candidate, scope unverified* (`"scope": "UNVERIFIED"`); say so in
the summary. The file is re-read in steps 16 and 26.

Ledger: `2 scope-notes`.

### 3. Resolve the target

Pin down the legal/parent entity. If the input is a domain, identify the company
behind it. If several companies share the name, do not wait for an answer: take
the entity whose primary domain is the one the user supplied; with a bare name,
take the largest exact-name match (by revenue or market cap), and list the
alternatives in `<outdir>/evidence/03-target.md`, in the ledger `--reason` and
in the "Left out for the operator" section of `REPORT.md`. Look up the
ticker/CIK (`https://www.sec.gov/files/company_tickers.json`), the LEI (GLEIF
name search) and the Wikidata Q-ID; write them to `03-target.md` (`none` when the
entity has none).

Ledger: `3 resolve-target`.

### 4. Model-knowledge pass

List every acquisition, merger, subsidiary and rebrand you already know of, with
the domain it used as a standalone company and the date if you know it. This is
usually most of the answer for well-known targets. Mark these entries
`"source": "model-knowledge"` until a later step verifies them, and save the
list as `<outdir>/evidence/04-model-knowledge.json`.

Ledger: `4 model-knowledge`.

### 5-12. Authoritative and search pass

Fill gaps and verify dates. Steps 5-12 are all performed, strongest tier first;
URLs, queries and API details are in
[`references/sources.md`](references/sources.md). For each entity record: name,
relationship, date, source URL. Each step writes
`<outdir>/evidence/<NN>-<source>.md` (or `.json` for API responses) listing the
URLs/queries used and the entities found.

**5. SEC EDGAR.** With the CIK from step 3, pull at least the five most recent
10-Ks and **diff Exhibit 21 ("Subsidiaries of the Registrant") year over year**:
new names are acquisitions, disappeared names are divestitures or mergers. This
gives the timeline for step 26. Then 8-K Item 2.01 (completed
acquisition/disposition) for exact dates, and S-4, SC 13D/G and DEF 14A for
merger descriptions, stakes and business units. Send a descriptive `User-Agent`
and stay under 10 requests/second:

```
curl -s -A "recon-research <your-contact>" "https://data.sec.gov/submissions/CIK<10-digit-cik>.json" -o <outdir>/evidence/05-sec-submissions.json
```

Objective condition: the target has no SEC CIK (not a US registrant) -> log the
three entries below not-performed with reason "target has no SEC CIK".
Ledger: `5 sec-exhibit21`, `5 sec-8k-2.01`, `5 sec-other-forms`.

**6. GLEIF.** Machine-readable parent/child edges, cross-border:

```
curl -s -g "https://api.gleif.org/api/v1/lei-records?filter[entity.legalName]=<name>" -o <outdir>/evidence/06-gleif-lei.json
curl -s "https://api.gleif.org/api/v1/lei-records/<LEI>/direct-children" -o <outdir>/evidence/06-gleif-children.json
```

Objective condition: the name search returns no LEI for the target -> the
`direct-children` call is logged not-performed with reason "target has no LEI".
Ledger: `6 gleif-lei`, `6 gleif-direct-children`.

**7. Company registries.** Query the registry of the parent's home jurisdiction
(UK Companies House, German Unternehmensregister/Handelsregister, EU e-Justice /
BRIS, Japan EDINET, Canada SEDAR+, Australia ASIC) for group structure and
*previous names*, and query OpenCorporates
(`https://opencorporates.com/companies?q=<name>`) for previous names and officer
overlaps. Objective condition: the parent is US-domiciled -> the
home-jurisdiction registry entry is logged not-performed with reason "parent is
US-domiciled; covered by step 5". OpenCorporates is queried for every target.
Ledger: `7 home-registry`, `7 opencorporates`.

**8. Wikidata SPARQL.** Run the query in `references/sources.md` with the
target's Q-ID (`P355`/`P199`/`P749` transitively, with `P856` official website);
it is machine-readable and gives domains directly:

```
curl -s -G -A "recon-research" "https://query.wikidata.org/sparql" --data-urlencode "format=json" --data-urlencode "query=<sparql>" -o <outdir>/evidence/08-wikidata.json
```

Objective condition: the target has no Wikidata Q-ID -> not-performed with
reason "target has no Wikidata Q-ID". Ledger: `8 wikidata`.

**9. Wikipedia.** Read "List of mergers and acquisitions by \<target\>" and the
infobox `subsidiaries` field of the target's article; follow the citations and
cite those, not Wikipedia itself. A target without such a list page is `done`
with `--count 0` for the list; the infobox is still read.
Ledger: `9 wikipedia-ma-list`, `9 wikipedia-infobox`.

**10. M&A databases.** Crunchbase
(`https://www.crunchbase.com/organization/<slug>/acquisitions`) and Tracxn
acquisition lists, plus the public CB Insights / PitchBook pages for the target.
A page behind a login wall is `failed` with reason "login wall".
Ledger: `10 crunchbase`, `10 tracxn`, `10 cbinsights-pitchbook`.

**11. The target's own pages.** Newsroom (`/press`, `/newsroom`, `/blog`
filtered for "acquisition"), investor-relations and "About / Our brands / Our
companies" pages, and recent news for deals after your knowledge cutoff.
Ledger: `11 newsroom`, `11 investor-relations`, `11 brands-pages`.

**12. Press and web searches.** Run every pattern below (the tagline ones are
the highest yield, because a hit is both the lead *and* the ownership evidence):

- `"a <target> company"`, `"part of <target>"`, `"<target>" "wholly owned subsidiary"`
- `"<target>" acquires`, `"<target>" "has acquired"`, `"<target>" completes acquisition of`, `"joins <target>"`, `"has been acquired by <target>"`
- `"<target>" divests OR sells OR "spins off"` (for the divested list)
- `site:linkedin.com/company "<target>" acquired`
- trade press for the target's sector (small deals the majors ignore)

Ledger: `12 search-taglines`, `12 search-acquisitions`, `12 search-divestitures`,
`12 search-linkedin`, `12 search-trade-press`.

When steps 4-11 have produced more than 30 deals, split steps 9-12 across
parallel search subagents by time period and merge their results; an agent with
no subagent tool runs the same queries sequentially. Coverage is identical
either way.

If web search is unavailable, steps 9-12 are logged not-performed with reason
"web search unavailable" (step 1), the output is marked unverified, and the run
continues with the direct-API steps.

**Corporate family scope:** include completed acquisitions and mergers,
subsidiaries, DBAs, rebrands/former names (the pre-rebrand domain often still
resolves or redirects, e.g. `facebook.com` -> `meta.com`), product brands an
acquired unit ran on its own domain, and acquisitions made by subsidiaries.
Include acqui-hires only if they came with a product or domain. Record **joint
ventures and majority stakes** with `relationship: "jv"` so they stay separate
(most programs exclude them). Leave out minority stakes, investments,
partnerships, and deals that were announced but abandoned or blocked. Record
**divestitures** with `relationship: "divested"`.

### 13. AS Rank pivot

Look the target up on CAIDA AS Rank to find acquisitions the earlier passes
missed. When a company is absorbed, its ASNs are usually re-registered to the
parent's org but keep their old AS names, so the ASNs under the target's org
name are a record of what it swallowed. Run from the directory that holds
`recon/` (use `python3` or `py -3` when `python` is not Python 3):

```bash
python <skill-dir>/scripts/asrank.py "<org name>" --orgs-only    # find the exact org name(s)
python <skill-dir>/scripts/asrank.py "<org name>" --limit 50 -o <outdir>/asrank.json   # orgs + every ASN under each, saved
python <skill-dir>/scripts/asrank.py --org-id <orgId>            # one exact org
```

Output is JSON on stdout. Use `-o` to keep the copy rather than shell redirection
(Windows PowerShell 5.1's `>` writes UTF-16, which other tools then misread).
The script calls the same public GraphQL API as the freeform search box on
https://asrank.caida.org. If the API is unreachable, retry once, then log
`13 asrank` failed with the error and continue.

- The org name is the registry (WHOIS) name, e.g. `T-Mobile USA, Inc.`, not the
  brand. Search a short distinctive substring first (`T-Mobile`), then keep only
  the entries that really are the target. One company often has several org
  records (per country, per registry, legacy entities); check them all and drop
  same-named orgs that are a different company. Conservative rule: keep only org
  records whose name matches the legal entity from step 3 or a confirmed
  subsidiary; list the dropped look-alikes in `REPORT.md` ("Left out for the
  operator").
- Read every AS name that is not just the target's own name. Each is a lead: a
  past acquisition, a spinout or a sub-brand. Example: under `T-Mobile USA, Inc.`
  the names `CLEARWIRE`, `USCELLULAR`, `USCC-ASN`, `OPEN-MOBILE-PUERTO-RICO`,
  `L3TV-AS`, `TMO-METRO` and `T-FIBER` point to Clearwire, UScellular, Open
  Mobile, Layer3 TV, MetroPCS and the T-Fiber brand.
- AS names are terse and sometimes opaque (`XX`, `DIAL-CALL`). Research each
  lead (a search for the AS name or ASN plus the target usually settles it) and
  write the result per AS name to `<outdir>/evidence/13-asnames.md`.
  **An AS name is a lead, not proof**; confirm it was an acquisition first.
- Feed each confirmed lead back through steps 5-12 and 14. Re-run the lookup for
  every acquired company that was itself an acquirer, under its own old org
  name, since some of its ASNs may never have been moved.
- Record all of the target's ASNs in the output; they are owned IP space for
  later steps. `asn-recon` expands them into prefixes and writes
  `recon/<project>/asn/cidrs.txt` / `cidrs-v6.txt` (`<asn-recon-dir>` = that
  skill's folder; the org name argument is required; see that skill for
  `--justify` and the review step):
  `python <asn-recon-dir>/scripts/asn_recon.py build "<org name>" --asns AS<n>,AS<n> --out recon/<project>/asn`

Ledger: `13 asrank` (`--outputs <outdir>/asrank.json --count <ASNs>`),
`13 asname-research` (`--count <leads researched>`), and one `13 asrank-rerun`
per acquired acquirer looked up (`not-performed` with reason "0 acquired
acquirers found" when there is none).

### 14. Entity -> domain hop

For every entity, find the domain it used as **its own primary site before the
deal**, not a page on the parent's site. Run all four techniques for every
entity and write the results to `<outdir>/evidence/14-domains.md`:

1. Wikidata `P856` official website (from step 8, or the entity's own Q-ID).
2. The acquisition press release (almost always links the acquired site).
3. LinkedIn company page -> Website field; Crunchbase; Wikipedia infobox.
4. Wayback Machine on the old site
   (`curl -s "https://web.archive.org/cdx/search/cdx?url=<domain>&output=json&limit=5&fl=timestamp,original,statuscode"`,
   then read a pre-deal snapshot): archived footers and asset URLs name sibling
   domains, and it shows what the site was before it redirected away.

Also capture: **ccTLD homes** (a German acquisition's primary is often `.de`),
**legacy pre-acquisition domains** (`getwiferion.com`, `wiferion-gmbh.de`, the
soft targets), and whether the old site now **redirects to the parent** (strong
ownership evidence; the redirecting apex is itself an asset). If an entity used
more than one primary domain, emit one entry per domain.

Be **public-suffix aware**: `co.uk`, `com.au`, `co.jp` are suffixes, not apexes;
never just take the last two labels.

**Never invent a domain.** A guessed `<companyname>.com` that belongs to someone
else sends testing at a third party. Every domain needs a source URL or a probe
that produced it; if you are inferring rather than reading or recalling it,
leave `domain` as `null` and keep the entry (the name is still useful).

Watch the traps listed at the end of `references/sources.md`: same name but a
different company, announced is not closed, asset purchase vs entity purchase,
regional licensees and franchisees.

Ledger: `14 wikidata-p856`, `14 press-release`, `14 linkedin-crunchbase-infobox`,
`14 wayback` (`--count` = domains each technique produced).

### 15. crt.sh organization search

For every entity, search certificates issued to its full legal name (include
`Inc`, `GmbH`, `Ltd`; `+` for spaces); certificates bought under that name
reveal domains no article mentions:

```
curl -s "https://crt.sh/?O=<Full+Legal+Name>&output=json" -o <outdir>/evidence/15-crtsh-<entity-slug>.json
```

Reduce `common_name` / `name_value` to registrable apexes (public-suffix aware)
and add them to the entity with the crt.sh URL as source. crt.sh is often slow:
retry twice with a 30 s pause before logging `failed`. Ledger: one `15 crtsh`
entry per entity (`--target "<entity>" --count <new apexes>`).

### 16. Candidate lists and DNS probing (dnsx)

Steps 16-23 are enumeration and fingerprinting only; nothing is exploited.
Starting this skill on an authorized engagement covers them. Write three lists
to `<outdir>`, one registrable apex per line, without a BOM (dnsx, httpx and
tlsx read them):

- `candidates.txt`: every apex found so far (steps 4-15), plus the parent apex
  as the comparison baseline.
- `candidates-probe.txt`: the subset that may be contacted directly. Conservative
  rule: the apex has a source URL (not model knowledge alone, not inferred), its
  entity is `acquired` / `merged` / `subsidiary` / `rebrand` (not `jv`, not
  `divested`), and `scope-notes.md` does not exclude it. The parent apex is
  included.
- `candidates-not-probed.txt`: everything else, as `<apex>  <reason>`. Write one
  ledger entry `16 scope-gate` with status `not-performed`, reason
  `scope not confirmed for <apex>[, <apex>...]`, and tell the user the one-line
  NOT PERFORMED message. When this list is empty, `16 scope-gate` is `done` with
  `--count 0`.

In PowerShell 5.1 `-Encoding utf8` adds a BOM, so use ASCII:

```powershell
$cands | Sort-Object -Unique | Set-Content -Encoding ascii <outdir>/candidates.txt
```

DNS lookups go to public resolvers, not to the candidate's hosts, so dnsx runs
on the full `candidates.txt` (same command in bash and PowerShell):

```
dnsx -l <outdir>/candidates.txt -a -cname -mx -ns -resp -silent -o <outdir>/candidates-dns.txt
```

Ledger: `16 candidates`, `16 scope-gate`, `16 dnsx`
(`--outputs <outdir>/candidates-dns.txt --count <apexes that resolved>`).

### 17. HTTP probing (httpx)

Rate-limit; `-t 50` is the ceiling. bash:

```bash
"${HTTPX_BIN:-httpx}" -l <outdir>/candidates-probe.txt -sc -title -server -ip -cdn -tech-detect -location -favicon -tls-grab -json -silent -t 50 -o <outdir>/candidates-httpx.json
```

PowerShell:

```powershell
$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }
& $httpx -l <outdir>/candidates-probe.txt -sc -title -server -ip -cdn -tech-detect -location -favicon -tls-grab -json -silent -t 50 -o <outdir>/candidates-httpx.json
```

`-favicon` and `-tls-grab` matter: the favicon mmh3 hash and the TLS
certificate organization are the two strongest cheap ownership signals.
`-location` shows redirects to a parent apex. Ledger: `17 httpx`
(`--count <live apexes>`).

### 18. TLS SAN / CN pivot (tlsx)

Same command in bash and PowerShell:

```
tlsx -l <outdir>/candidates-probe.txt -san -cn -so -silent -json -o <outdir>/pivot-tlsx.json
```

A certificate covering a known apex and an unknown one is direct proof; `-so`
shows the subject organization. Reduce every SAN / CN to its registrable apex
and add apexes not yet in `candidates.txt` to `<outdir>/new-apexes-round1.txt`
with the certificate as evidence. Ledger: `18 tlsx` (`--count <new apexes>`).

### 19. Favicon pivot (uncover + Shodan)

For each distinct mmh3 `favicon` value in `candidates-httpx.json` belonging to
an apex with a source-backed ownership link:

```
uncover -q "http.favicon.hash:<hash>" -e shodan -limit 200 -silent -o <outdir>/pivot-favicon-<hash>.txt
```

(uncover reads `SHODAN_API_KEY` from the environment.) Resolve hits to apexes
(reverse DNS / certificate names in the result) and add unknown ones to
`new-apexes-round1.txt`. A default framework favicon shared by thousands of
unrelated hosts is evidence of nothing; note it and move on.

Blocking facts, each logged not-performed with its reason: `SHODAN_API_KEY not
set` (tell the user how to get the key, see Prerequisites); `step 17 produced 0
favicon hashes`. Ledger: one `19 uncover-favicon` entry per hash
(`--count <hits>`), or the single not-performed entry.

### 20. Analytics-ID pivot (analyticsrelationships)

Shared GA / GTM / AdSense IDs mean the same marketing team. Run it for every
apex in `candidates-probe.txt` that responded in step 17 (it fetches the page)
and append to `<outdir>/pivot-analytics.txt`:

```bash
analyticsrelationships -u https://<apex> >> <outdir>/pivot-analytics.txt
```

```powershell
analyticsrelationships -u https://<apex> | Out-File -Append -Encoding ascii <outdir>/pivot-analytics.txt
```

Add related domains not yet known to `new-apexes-round1.txt`. Blocking fact:
step 17 found 0 live apexes -> not-performed with reason "0 live apexes from
step 17". Ledger: `20 analyticsrelationships` (`--count <related domains>`).

### 21. GitHub org footprint (enumerepo)

Acquired teams keep their old GitHub org, and it leaks domains. Collect org
handles seen as `github.com/<org>` links in steps 11, 12, 14 and 17 (entity
sites, press pages, Wayback snapshots) plus the handle found by searching
`"<entity>" site:github.com`; never guess a handle. Write them to
`<outdir>/gh-orgs.txt` (ASCII), then:

```bash
enumerepo -token-string "$GITHUB_TOKEN" -usernames <outdir>/gh-orgs.txt -o <outdir>/pivot-repos.json
```

```powershell
enumerepo -token-string $env:GITHUB_TOKEN -usernames <outdir>/gh-orgs.txt -o <outdir>/pivot-repos.json
```

enumerepo only accepts the token as a flag, so expand it from the environment
variable as shown; never paste the literal token. Read repository homepage URLs
and descriptions for domains and add unknown apexes to `new-apexes-round1.txt`.

Blocking facts, each logged not-performed with its reason: `GITHUB_TOKEN not
set` (tell the user how to get the token, see Prerequisites); `0 GitHub org
handles found`. Ledger: `21 gh-orgs`, `21 enumerepo` (`--count <repos>`).

### 22. WHOIS / RDAP registrant

For every apex in `candidates.txt` (registry lookups, no contact with the
host). Primary: RDAP, portable and machine-readable:

```
curl -sL "https://rdap.org/domain/<domain>" -o <outdir>/evidence/22-rdap-<domain>.json
```

Fallback when RDAP fails or the TLD has no RDAP service: the `whois` CLI;
bash `whois <domain> | grep -iE 'registrant|organization|email'`;
PowerShell `whois <domain> | Select-String -Pattern 'Registrant|Organization|Email'`.
Both attempts are logged. Ignore privacy-protected values. Add every
non-private registrant org and email to `<outdir>/pivots-registrant.txt`; a
registrant org equal to the parent or the entity's legal name is ownership
evidence. Ledger: `22 rdap` (`--count <apexes answered>`), and `22 whois` for
the apexes that needed the fallback (`not-performed` with reason "RDAP answered
for all apexes" when none did).

### 23. MX / NS comparison

From `candidates-dns.txt` (step 16), compare each candidate's MX and NS records
with the parent apex's and with those of every source-backed owned apex. Write
`<outdir>/pivot-mxns.txt`, one line per apex:
`<apex>  mx=<shared|different|none>  ns=<shared|different>  <matching hosts>`.
A shared corporate mail host or a private/vanity nameserver is LIKELY-grade
evidence; shared Google / Microsoft 365 MX or a mass-market DNS provider
(Cloudflare, Route 53, registrar default) proves nothing on its own. Blocking
fact: step 16 dnsx was not performed -> not-performed with reason "no dnsx
output". Ledger: `23 mx-ns-compare` (`--count <apexes sharing MX or NS>`).

### 24. Second round

Sort-unique `new-apexes-round1.txt`, run each new apex through the traps check
in step 14, append it to `candidates.txt` (and to `candidates-probe.txt` only
when a certificate, redirect or registrant ties it to the parent or an owned
entity; otherwise to `candidates-not-probed.txt`), and run steps 14-23 again for
the new apexes only, writing outputs with a `-round2` suffix. Two rounds is the
maximum: apexes that first appear in round 2 are not pivoted further; they go to
`apexes-review.txt` and to "Left out for the operator".

Objective condition: round 1 added 0 new apexes -> `24 round2` not-performed
with reason "round 1 added 0 new apexes". Otherwise ledger: `24 round2` plus one
entry per tool re-run (`24 domain-hop`, `24 crtsh`, `24 dnsx`, `24 httpx`,
`24 tlsx`, `24 uncover-favicon`, `24 analyticsrelationships`, `24 enumerepo`,
`24 rdap`, `24 mx-ns-compare`).

### 25. Verdicts

Assign a verdict to every apex from the evidence you actually saw (not grep
counts). These are the package-wide apex verdicts, shared with `apex-discovery`
and the other apex skills:

| Verdict | Meaning | Typical evidence |
|---|---|---|
| **OWNED** | Ownership documented or provable | Named in Exhibit 21 or an official acquisition release; redirects to a parent apex; TLS cert `O=` is the parent; registrant org is the parent; parent copyright footer |
| **LIKELY** | Strong circumstantial ownership, or plausible but needing a human call | Shared GA/favicon/MX/NS with an OWNED apex; parent-branded site; parent's ASN. Weaker cases (name match only, model knowledge only) are LIKELY with `"low_confidence": true` and a `note` saying why |
| **PARKED** | Registered but parked/for sale, no live ownership signal | Registrar parking page, for-sale lander, no content |
| **UNRELATED** | Not theirs | Different owner, cybersquat, unrelated same-name org, or divested |

Reason from the actual probe output and cite the specific evidence. A shared
cloud IP alone (AWS proves nothing) is at most LIKELY with `low_confidence`.

For an apex with no probe data (it sat in `candidates-not-probed.txt`, or a
probing tool was logged failed / not-performed), set the verdict from source
evidence: a tier-1 filing or official release = OWNED; a reputable M&A database
= LIKELY; model knowledge only = LIKELY with `low_confidence`; and say in its
`note` which probe is missing.

Ledger: `25 verdicts` (`--count <apexes rated>`).

### 26. Timeline, divestitures and scope buckets

For every OWNED/LIKELY apex, record the acquisition date and check for a
later sale (Exhibit 21 diffs and the divestiture queries catch these):

- A company the target **sold** is out of scope no matter how strongly stale
  DNS still ties them together. Keep it in the JSON as `relationship: "divested"`,
  `verdict: "UNRELATED"`, `scope: "OUT OF SCOPE"`, and list it in `divested.txt`.
- A company acquired **recently** may sit inside the integration grace period.

Re-read `scope-notes.md` and bucket every apex as **IN SCOPE** / **GRACE PERIOD**
/ **NEEDS CLARIFICATION** / **OUT OF SCOPE**, each with a one-line reason. If the
program's wording is ambiguous about acquisitions, use NEEDS CLARIFICATION and
tell the user to ask the program. Without scope text, use
`"scope": "UNVERIFIED"`. Confirming ownership is not authorization to test.

Ledger: `26 timeline-divestitures`, `26 scope-buckets`.

### 27. Write the outputs

Save the JSON as `<outdir>/<target>-acquisitions.json`. The example uses
documentation-reserved names, ASNs and domains; never copy them as real data.

```json
{
  "target": "Example Corp",
  "target_domain": "example.com",
  "project": "example",
  "generated": "2026-11-10",
  "unverified": false,
  "acquisitions": [
    {
      "name": "Acme Widgets",
      "domain": "acmewidgets.example",
      "date": "2019-03-14",
      "source": "https://example.com/press/example-acquires-acme",
      "relationship": "acquired",
      "verdict": "OWNED",
      "scope": "IN SCOPE"
    },
    {
      "name": "Foo Labs",
      "domain": "foolabs.example",
      "date": null,
      "source": "model-knowledge",
      "relationship": "acquired",
      "verdict": "LIKELY",
      "low_confidence": true,
      "note": "model knowledge only; no filing or release found",
      "scope": "UNVERIFIED"
    },
    {
      "name": "Bar Wireless",
      "domain": "barwireless.example",
      "date": "2012",
      "source": "https://example.com/news/example-buys-bar-wireless",
      "asns": [64500],
      "relationship": "divested",
      "verdict": "UNRELATED",
      "scope": "OUT OF SCOPE"
    }
  ],
  "asns": [
    { "asn": 64496, "as_name": "EXAMPLE-AS", "org_name": "Example Corp, Inc." },
    { "asn": 64500, "as_name": "BARWIRELESS", "org_name": "Example Corp, Inc." }
  ]
}
```

Field rules:

- `unverified`: `true` when web search was unavailable (steps 9-12
  not-performed), so entries rest on model knowledge and direct APIs only;
  otherwise `false`.
- `name`: the entity's name as it was known when independent (or the former
  name, for a rebrand).
- `domain`: bare registrable domain, lowercase, no scheme, path or `www.`
  (`acmewidgets.example`, not `https://www.acmewidgets.example/`). `null` if none found.
- `date`: ISO 8601 at the precision you verified: `YYYY-MM-DD`, `YYYY-MM` or
  `YYYY`. Prefer the announcement date; use the close date if that is all you
  have. **Only a verified or confidently known date**, otherwise `null`. A wrong
  date is worse than a missing one.
- `source`: the URL that confirmed the entry, or `"model-knowledge"` if unchecked.
- `asns` (on an entry): ASNs from AS Rank whose AS names belong to that entity;
  present whenever step 13 tied an ASN to the entity, absent when it tied none.
- `relationship`: `acquired` | `merged` | `subsidiary` | `rebrand` | `jv` | `divested`.
- `verdict`: `OWNED` | `LIKELY` | `PARKED` | `UNRELATED` (step 25).
- `low_confidence`, `note`: set `low_confidence: true` with a `note` on every
  weak LIKELY entry (the old "possible" tier); absent on all other entries,
  except a `note` that records a missing probe.
- `scope`: `IN SCOPE` | `GRACE PERIOD` | `NEEDS CLARIFICATION` | `OUT OF SCOPE` | `UNVERIFIED` (step 26).
- `asns` (top level): every ASN on the target's AS Rank org records, with AS
  name and exact org name. Empty array if none.

Sort `acquisitions` newest first, `null` dates last.

Hand-off files in `<outdir>` (one item per line); all are written on every run,
empty when there is nothing to list:

- `apexes-owned.txt`: the package-wide apex hand-off. One registrable apex per
  line, **verdict OWNED only**, sorted unique, ASCII, no BOM (LF or CRLF fine).
  `apex-discovery` merges it into `recon/<project>/apex/apexes-all-owned.txt`,
  which then feeds `subdomain-orchestrator` (one run per apex). Scope buckets
  live in the JSON and `REPORT.md`; check them before testing any line.
- `apexes-review.txt`: LIKELY apexes (low-confidence ones marked) for a human call.
- `divested.txt`: divested apexes; do not test.
- `pivots-registrant.txt`: registrant orgs/emails for `reverse-whois-recon`. That
  skill has no input for this file: copy the org lines into its
  `recon/<project>/revwhois/pivots-companies.txt` and the email lines into
  `recon/<project>/revwhois/pivots-emails.txt`, then run its `reverse` step.
- `REPORT.md`, with these sections in order:
  1. Header (target, date; the word `UNVERIFIED` when `unverified` is true).
  2. Corporate family tree `| Entity | Relationship | Date | Source |` (every
     entity, including those with no domain).
  3. Apex table `| Apex | Entity | Relationship | Date | Verdict | Evidence | Scope |`.
  4. **Performed / Not performed**: `| Step | Tool / technique | Target | Status | Reason |`,
     one row per ledger entry of this run, every tool and technique listed,
     taken from `recon/<project>/run-ledger.jsonl` (same command in bash and
     PowerShell):
     ```
     python -c "import json,sys;[print('| %s | %s | %s | %s | %s |'%(e['step'],e['tool'],e['target'] or '-',e['status'],e['reason'] or '-')) for e in map(json.loads,open(sys.argv[1])) if e['skill']=='recon-acquisition-search']" recon/<project>/run-ledger.jsonl
     ```
  5. Left out for the operator: same-name alternatives (step 3), dropped AS Rank
     orgs (step 13), `candidates-not-probed.txt` with reasons (step 16), apexes
     found in round 2 and not pivoted (step 24), AS names not identified.
  6. Scope caveats.

Write the `.txt` hand-off files without a BOM. PowerShell 5.1:

```powershell
$owned | Sort-Object -Unique | Set-Content -Encoding ascii <outdir>/apexes-owned.txt
```

bash:

```bash
LC_ALL=C sort -u <owned-list> > <outdir>/apexes-owned.txt
```

Ledger: `27 acquisitions-json`, `27 apexes-owned` (`--count <lines>`),
`27 apexes-review`, `27 divested`, `27 pivots-registrant`, `27 report`.

### 28. Final report and hand-off

Print to the user:

1. The JSON in a `json` code block.
2. The **Performed / Not performed** table from `REPORT.md` section 4 (every
   tool and technique with status and reason, from the ledger).
3. A two- or three-line summary: entities found, how many have domains, how
   many OWNED/in scope, how many dates are unverified, how many ASNs and which
   entities AS Rank surfaced, AS names you could not identify, anything notable
   (divested units, JVs, entries needing a manual check, whether the output is
   UNVERIFIED), and the **single highest-value next target**, usually the oldest
   acquisition still running its own pre-acquisition stack.

Remind the user to confirm program scope before testing anything on the list,
then hand off to `apex-discovery` (step 2 of the funnel).

Ledger: `28 final-report`.

### 29. Ledger check

Read `recon/<project>/run-ledger.jsonl` and confirm that every checklist number
1-28 and every tool / source / technique named in a `Ledger:` line above has an
entry for this target. Write any missing entry now with its true status (a step
that was not run is `not-performed` with the reason). Then list every `failed`
and `not-performed` entry to the user, one line each, in the
`NOT PERFORMED: recon-acquisition-search / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`
form, with how to fix it (the key to set, the tool to install). Finish with
`29 ledger-check` (`--count <failed + not-performed entries>`).

## Related skills

Run this skill first in the recon funnel (step 1); its outputs feed the others.

| Skill | Use it for |
|---|---|
| `apex-discovery` | Step 2 and consolidation hub: brand/TLD variants and registrar/WHOIS/DNS checks; merges this skill's `apexes-owned.txt` into `recon/<project>/apex/apexes-all-owned.txt` |
| `reverse-whois-recon` | Step 3 pivot: registrant pivots from `pivots-registrant.txt` (copied into its `pivots-companies.txt` / `pivots-emails.txt`) |
| `cert-recon` | Step 3 pivot: certificate-based apex discovery (consumes `asn-recon`'s CIDR lists) |
| `asn-recon` | Step 3 pivot: prefixes/IP space for the ASNs in the JSON (`build "<org name>" --asns AS<n>,AS<n>`), written to `recon/<project>/asn/cidrs.txt` and `cidrs-v6.txt` |
| `recon-tenant-domains` | Step 3 pivot: other apexes in the same Microsoft 365 tenant |
| `subdomain-orchestrator` | Step 4: subdomain enumeration, once per apex in `recon/<project>/apex/apexes-all-owned.txt` |
| `asm-report` | Step 5: reads everything under `recon/<project>/` |

## Rules of engagement

- Run this skill only on an authorized engagement with an in-scope target; that
  and "no target given" are the only stop conditions.
- Steps 3-15 and 22 are passive research (public registries, databases, search,
  certificate logs). Steps 16-21 and 23 are enumeration and fingerprinting only,
  never exploitation; hosts are contacted directly only for apexes in
  `candidates-probe.txt` (step 16), and everything held back is logged
  `scope not confirmed for <apex>`.
- Do not test an asset until it is scope-bucketed (step 26).
- Rate-limit third-party APIs (SEC: under 10 req/s with a descriptive
  User-Agent; httpx `-t 50` ceiling).
- Cite a source for every entity and every domain. An unsourced claim is a wrong claim.
