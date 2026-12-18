---
name: recon-tenant-domains
description: From a single domain, enumerate the other apex domains registered in the same Microsoft 365 / Entra ID (Azure AD) tenant, then find the org's other tenants by name and enumerate those too. Uses the tenant.fyi snapshot database to get the tenant ID and every domain in it, keeps only true apex (registrable, eTLD+1) domains, and tags each with its sign-in type (Managed vs Federated, plus the STS host). Writes JSON plus apexes-owned.txt to recon/<project>/tenant for the apex-discovery merge. One Python 3 standard-library script, any OS, no API key. Use for authorized recon, bug bounty scope expansion, and attack-surface mapping whenever the user asks for Microsoft tenant enumeration, tenant domains, sibling apex domains in the same tenant, a checkmdi / AADInternals / Get-FederationInformation style lookup, or says "tenant recon" / "recon tenant domains for X", even if they don't name this skill. Part of the recon- skill family.
---

## Checklist

Run these in order; tick each off as you go. Every item is performed on every run and gets a ledger entry.

- [ ] 1. Confirm a target domain was given and it is in scope for an authorized engagement (the only two stop conditions; this skill does not check scope itself)
- [ ] 2. Prerequisite check + auto-install: Python 3.8+ (`python3 --version` / `python --version` / `py -3 --version`); if missing, install it with the Auto-install command for the OS and re-check
- [ ] 3. Pick `<project>` (default: the target's registrable apex) and run from the working directory that holds `recon/`
- [ ] 4. Public Suffix List data file: bundled `scripts/.cache/public_suffix_list.dat` present, refreshed from publicsuffix.org when older than 30 days (the script does it; download it by hand if the file is gone)
- [ ] 5. Normalize the input (URL / subdomain / wildcard -> bare domain), done by the script
- [ ] 6. Tenant lookup for the seed domain on tenant.fyi (`/api/domains/<domain>`) to get its tenant ID; run with `--include-inactive`, never `--managed-only`
- [ ] 7. Apex retry: the script retries with the seed's apex when the exact name is not in a tenant; when the seed is a subdomain that was found by its exact name, run the script again on the apex
- [ ] 8. Pull every domain in that tenant (`/api/tenants/<tenant_id>`, paged, 500 per page), former domains included
- [ ] 9. Classify each domain with the Public Suffix List (ICANN section): apex, subdomain, or Microsoft-issued `*.onmicrosoft.*`
- [ ] 10. Fetch sign-in type (`Managed` / `Federated`) and STS host for every apex (`/api/domains?d=`, 50 per request)
- [ ] 11. Confirm the three files exist in `recon/<project>/tenant/` (or `--out <outdir>`): `<domain>-tenant-domains.json`, `<domain>-apex.txt`, `apexes-owned.txt`
- [ ] 12. MSP / shared-tenant sanity check: tenant name vs target org, size and thematic mix of the apex list
- [ ] 13. Hand-off decision: single-org tenant -> `apexes-owned.txt` is handed off; mixed / MSP tenant -> re-run with `--shared-tenant` and log the hand-off as not-performed with the reason
- [ ] 14. Record federated apexes and their STS hosts (ADFS / Okta / Ping) as recon leads
- [ ] 15. Find the org's other tenants: `--search-tenants "<org name>" --project <project>`
- [ ] 16. Re-run items 6-14 on one domain from each tenant whose name matches the org (fallback `--tenant-id <id>`), same `--project`; `apexes-owned.txt` accumulates
- [ ] 17. Final report: the JSON, a 2-3 line summary, the "Performed / Not performed" table from the ledger, and the hand-off (apex-discovery merge, then `subdomain-orchestrator` per owned apex, then `asn-recon`)
- [ ] 18. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every checklist item, tool and data source is mandatory on every run. There is no reduced mode.
- A missing or broken tool is installed without asking (Auto-install column below), then its check is re-run and the step retried; a success after that is logged `done-after-install`.
- If it still fails (install failed, tenant.fyi down or rate-limited, step errors), the run never stops:
  (a) write a ledger entry `failed` or `not-performed` with the concrete reason and the install attempt,
  (b) tell the user at once in one line:
  `NOT PERFORMED: recon-tenant-domains / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`,
  (c) continue with the next step.
- A step may only be left out because of an objective input fact (seed is already its apex, seed is in no tenant, tenant has 0 apexes, no other tenant matches the org); that is logged `not-performed` with that reason.
- Never wait for an answer from the user mid-run: apply the stated rule, log what was left out.
- Ledger: one entry per checklist item, per target (seed and every extra tenant), and one per tool/source inside an item. `--step` starts with the item number. `done` requires the output file to exist (`--outputs`, `--count`); a step that ran and found nothing is `done` with `--count 0`.
  ```
  python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill recon-tenant-domains \
      --target <domain-or-tenant-id> --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  (one line in PowerShell; `python` or `py -3` on Windows). It appends to `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md`.
- The only things that stop this skill: no target given, or the target is not authorized / in scope.

# Recon: Tenant Domains (apex enumeration via Microsoft tenant)

An organization verifies every domain it uses with Microsoft 365 inside one Entra
ID tenant. Given one of those domains, the tenant's full domain list reveals the
org's other **apex domains**: acquisitions, brands, and internal names that
never link to each other in DNS. This is horizontal recon.

The old live technique (`checkmdi`, AADInternals, Autodiscover
`GetFederationInformation`) is unreliable now: Microsoft restricted the endpoint
and only some back-end servers still return the full list. **tenant.fyi** keeps a
snapshot database of tenant -> domain mappings, with a keyless JSON API. This
skill uses that API, not HTML scraping (the site's robots.txt disallows crawling
pages; the API is the published interface).

- Input: a domain (`<target>`). A URL or subdomain is fine; it is normalized.
- Output: JSON on stdout (schema below), plus files in `recon/<project>/tenant/`
  (or the `--out <outdir>` you give; an explicit outdir always wins), plus ledger
  entries in `recon/<project>/`.
- Helpers: `scripts/tenant_domains.py` (Python 3, standard library only, no API
  key) and `scripts/ledger.py` (run ledger).

## Where this fits

The recon- package runs as a funnel; every skill writes under `recon/<project>/`:

1. `recon-acquisition-search` (corporate entities bought + their domains)
2. `apex-discovery` (brand/TLD variants, registrar/WHOIS/DNS checks, and the
   consolidation hub: merges every `recon/<project>/*/apexes-owned.txt` into
   `recon/<project>/apex/apexes-all-owned.txt`)
3. pivots that find more apexes / IP space: `reverse-whois-recon`, `cert-recon`,
   `asn-recon`, **`recon-tenant-domains` (this skill)**; re-run the apex-discovery
   merge after them
4. `subdomain-orchestrator` once per owned apex (drives `subdomain-passive`,
   `subdomain-brute`, `subdomain-permutations`, `subdomain-prober`)
5. `asm-report` reads `recon/<project>/`

This skill's hand-off file is `recon/<project>/tenant/apexes-owned.txt`.

## Prerequisites

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3.8+ (stdlib only, no pip packages) | `python3 --version` (Linux/macOS) or `python --version` / `py -3 --version` (Windows) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements`, else `scoop install python`, else `choco install python -y`. macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3`, else `sudo -n dnf install -y python3`, else `sudo -n pacman -S --noconfirm python` (never an interactive sudo prompt). Open a new shell and re-run the check. | Log not-performed with reason, tell the user, continue. Lost: every item of this skill (no tenant data, no files). `ledger.py` needs Python too, so append the NOT PERFORMED lines to `recon/<project>/RUN-LOG.md` as plain text. |
| HTTPS access to `tenant.fyi` (no account, no API key) | The lookup in item 6 is the check: the script exits 1 with `[x] network error talking to tenant.fyi` or `[x] tenant.fyi kept rate-limiting (429)` when it cannot get an answer (after its own retries with backoff). | Nothing to install. Wait 60 s and run the same command once more. | Log not-performed with reason, tell the user, continue. Lost: the tenant ID and every domain of that tenant (there is no offline source for tenant data). |
| Public Suffix List (data file) | `scripts/.cache/public_suffix_list.dat` exists; the script refreshes it from https://publicsuffix.org/list/public_suffix_list.dat when older than 30 days | Automatic in the script. File gone and the refresh failed: bash `curl -fsSL https://publicsuffix.org/list/public_suffix_list.dat -o <skill-dir>/scripts/.cache/public_suffix_list.dat`; PowerShell `Invoke-WebRequest -Uri https://publicsuffix.org/list/public_suffix_list.dat -OutFile <skill-dir>\scripts\.cache\public_suffix_list.dat` | Log not-performed with reason, tell the user, continue. The script then splits apex/subdomain with a rough heuristic and says so in the `psl` field; lost: exact apex detection under multi-label suffixes. |
| `scripts/ledger.py` (ships with the skill) | `python3 <skill-dir>/scripts/ledger.py --help` | Nothing to install (Python stdlib). | Append the entries to `recon/<project>/RUN-LOG.md` as plain text, tell the user, continue. |

When the skill folder is read-only, set `RECON_PSL_CACHE` to a writable file
path so the refreshed list can be cached. bash:
`export RECON_PSL_CACHE="$HOME/.cache/public_suffix_list.dat"`; PowerShell:
`$env:RECON_PSL_CACHE = "$HOME\.cache\public_suffix_list.dat"`. The bundled copy is
not used when this is set, so the first run must be able to download the list
(otherwise the heuristic fallback applies). A read-only skill folder without the
variable still works: the downloaded list is used without being cached.

No other tools, wordlists or resolvers are needed.

## Workflow

Run commands from your working directory (the one that holds, or will hold,
`recon/`), with the skill's path in front of the script: `<skill-dir>` below means
this skill's folder (the one containing this SKILL.md). The default output path
`recon/<project>/tenant` is relative to the current directory, so do not run from
inside the skill folder unless you pass an absolute `--out`. Use `python3` on
Linux/macOS and `python` (or `py -3`) on Windows; the arguments are identical on
every OS. The section numbers below are the checklist item numbers.

### 1-3. Target, prerequisites, project

1. No target, or the target is not authorized / in scope: stop and say so.
   Otherwise log item 1 `done` (`--tool operator`).
2. Run the Python version check. Missing or older than 3.8: run the Auto-install
   command for the OS, re-run the check, log `done-after-install` (or tell the
   user as the table says). Present: log `done` (`--tool python`).
3. `<project>` is the engagement's project name; default is the target's
   registrable apex. Use the same `<project>` for every command of the run. Log
   item 3 `done` (`--tool operator`).

### 4. Public Suffix List

Check that `<skill-dir>/scripts/.cache/public_suffix_list.dat` (or the
`RECON_PSL_CACHE` file) exists. The script refreshes it by itself; if the file is
gone, download it with the Auto-install command first. After the run, the JSON
field `psl` is the evidence: `publicsuffix.org (ICANN section)` -> log item 4
`done` (`--tool publicsuffix.org --outputs <psl file>`); `heuristic fallback (PSL
unavailable)` -> log `failed` with that reason and tell the user.

### 5-11. Run the lookup (seed domain)

```
python3 <skill-dir>/scripts/tenant_domains.py <target> --project <project> --include-inactive
```

`--include-inactive` is always passed and `--managed-only` is never passed on a
run of this skill (see Options). JSON goes to stdout, warnings and the
`[+] wrote ...` lines to stderr.

What the script does, and the ledger entry for each item (target = the queried
domain; `--tool tenant_domains.py` unless noted; `--outputs` = the JSON file):

| Item | What happens | Evidence in the JSON | Ledger |
|---|---|---|---|
| 5 | input normalized to a bare ASCII domain | `query` | `done`; `[x] '<x>' does not look like a domain` -> `failed`, then items 6-14 `not-performed` with that reason |
| 6 | `GET https://tenant.fyi/api/domains/{domain}` -> tenant ID (`--tool tenant.fyi`) | `in_tenant`, `tenant_id`, `looked_up` | `done --count 1` when in a tenant, `done --count 0` when not |
| 7 | apex retry, see below | `query_apex`, `looked_up` | see below |
| 8 | `GET /api/tenants/{tenant_id}?size=500&page=N` (paged) -> every domain in the tenant (`--tool tenant.fyi`) | `tenant_domain_count` | `done --count <tenant_domain_count>`; `[x] tenant lookup failed` -> `failed` |
| 9 | each domain classified: apex (eTLD+1 per the PSL, ICANN section), subdomain, or Microsoft-issued (`*.onmicrosoft.com`, `.us`, `.de`, `*.partner.onmschina.cn`); only apexes go in the main result, the others are listed separately so nothing is silently lost | `apex_domain_count`, `subdomains_in_tenant`, `onmicrosoft_domains` | `done --count <apex_domain_count>` |
| 10 | `GET /api/domains?d=a,b,c` (50 per request) -> `sign_in` and `sts` per apex (`--tool tenant.fyi`) | `sign_in_failed_domains` (0 = all answered) | `done --count <apexes>`; `sign_in_failed_domains` > 0 -> `failed` with the number; 0 apexes -> `not-performed`, reason "tenant has 0 apex domains" |
| 11 | files written; verify each exists | the three `[+] wrote ...` paths | `done --outputs <the three files> --count <lines in apexes-owned.txt>`; a missing file -> `failed` |

Each apex also gets a package verdict: `OWNED` if it is currently in the
target's tenant, `LIKELY` if it is a former tenant domain.

**Item 7, apex retry.** Compare `query`, `query_apex` and `looked_up`:

- `query` equals `query_apex`: the seed is already its apex. Log `not-performed`,
  reason "seed is already its apex".
- `looked_up` equals `query_apex` (differs from `query`), or `in_tenant` is
  false: the script already retried with the apex. Log `done` (`--count 1` or `0`).
- `looked_up` equals `query` and `query` is a subdomain: the apex was not asked,
  and it can sit in a different tenant. Run the script again on `<query_apex>`
  with the same `--project --include-inactive`, log `done`, and apply items 8-14
  to that result as a second target.

**tenant.fyi unreachable or rate-limited.** The script retries by itself (4
attempts; 11 s wait per 429, growing waits for 502/503/504 and network errors).
If it still exits with `[x] network error talking to tenant.fyi` or
`[x] tenant.fyi kept rate-limiting (429)`, wait 60 s and run the same command once
more. Still failing: log item 6 `not-performed` (`--tool tenant.fyi`, reason = the
`[x]` line, both attempts named), log items 7-14 `not-performed` with reason
"tenant.fyi unreachable", send the NOT PERFORMED line, and continue with item 15.

**Seed in no tenant.** If `in_tenant` is `false` after the apex retry, report
`lookup_status` (and `live_check`) plainly; do not guess. Items 8-10 and 12-14 are
logged `not-performed` with reason "seed not in any tenant known to tenant.fyi
(lookup_status=<value>)"; item 11 is still `done` (the files exist, lists empty);
continue with item 15.

Options (complete list, as in `--help`):

- `<target>` (positional `domain`): the domain to look up.
- `--project <project>`: folder name under `recon/` (default: the target's
  registrable apex). Always pass the engagement's `<project>`.
- `--out <outdir>`: write the files here instead of `recon/<project>/tenant`.
  The directory is created if needed.
- `--include-inactive`: also include domains that have since moved to another
  tenant or been removed (`status: "former"`, with `first_seen` / `last_seen`,
  verdict `LIKELY`) in `apex_domains`. Always on for this skill. Former domains
  never go into `apexes-owned.txt`.
- `--managed-only`: drops Federated and unknown sign-in apexes from
  `apex_domains` and empties `federated_apex_domains`. Not used by this skill
  because it removes results; the Managed-only answer is already the
  `managed_apex_domains` array of the full run.
- `--shared-tenant`: for an MSP / reseller / mixed tenant (item 13). Every apex
  gets verdict `LIKELY`, `shared_tenant` is `true`, and this tenant's apexes are
  taken out of `apexes-owned.txt`.
- `--tenant-id <uuid>`: enumerate a tenant directly, without a domain lookup
  (item 16 fallback). Needs `--project` or `--out`; files are named
  `<tenant-id>-tenant-domains.json` / `<tenant-id>-apex.txt`.
- `--search-tenants "<org name>"`: tenant search by name (item 15); a separate
  mode, any domain argument given with it is ignored.

Files written (always, to `recon/<project>/tenant/` or `<outdir>`):

| File | Content |
|---|---|
| `<domain>-tenant-domains.json` | the full JSON result for this query |
| `<domain>-apex.txt` | one apex per line from `apex_domains` (active and former) |
| `apexes-owned.txt` | hand-off file: verdict `OWNED` apexes only (active in the tenant), one per line, sorted unique, ASCII (punycode), LF, no BOM. Merged with the existing file, so runs for the org's other tenants accumulate in it |
| `tenant-search-<name>.json` | raw tenant search result of item 15 |

### 12. MSP / shared-tenant sanity check

Decide with this rule, without asking the user. The tenant is **shared** when
either holds:

- `tenant_name` (and every entry of `tenant_names`) has no word in common with
  the target organization's name or the seed apex's leading label, after
  dropping legal suffixes (inc, llc, ltd, gmbh, corp, co, sa, plc, ag, bv); or
- the tenant name describes a provider (MSP, hosting, IT services, reseller,
  consulting, cloud solutions) and the apex list is thematically mixed: many
  apexes with unrelated brand names and no shared naming root.

Otherwise it is a **single-org** tenant. Log item 12 `done` (`--tool operator`,
`--outputs` the JSON file, `--reason "single-org"` or `--reason "shared: <why>"`).

### 13. Hand-off decision

- Single-org: `apexes-owned.txt` stands as written. Log item 13 `done`
  (`--outputs recon/<project>/tenant/apexes-owned.txt --count <lines>`).
- Shared: the `OWNED` verdicts are wrong for this target, so the tenant is not
  handed off. Re-run the same command with `--shared-tenant` added:
  ```
  python3 <skill-dir>/scripts/tenant_domains.py <target> --project <project> --include-inactive --shared-tenant
  ```
  It rewrites the JSON with verdict `LIKELY` and removes this tenant's apexes
  from `apexes-owned.txt` (apexes from other tenants stay). Mark apexes that
  clearly belong to someone else as `UNRELATED` in your report. Log item 13
  `not-performed` with reason "mixed/MSP tenant '<tenant_name>': <n> apexes kept
  as LIKELY, not handed off" and send the NOT PERFORMED line.

### 14. Federated apexes and STS hosts

List `federated_apex_domains` with the `sts` value of each from `apex_domains`
(ADFS / Okta / Ping host). The STS host is itself a recon lead; it goes in the
final report. Log item 14 `done` (`--outputs` the JSON file, `--count <federated
apexes>`; 0 is a valid result).

### 15. Find the org's other tenants

Big orgs often run more than one tenant (regional, M&A, gov cloud). The lookup
follows only the queried domain's tenant. Search by name on every run:

```
python3 <skill-dir>/scripts/tenant_domains.py --search-tenants "<org name>" --project <project>
```

`<org name>` is the `tenant_name` from item 6 without its legal suffix; if the
seed was in no tenant, the organization name the user gave, else the seed apex's
leading label. This prints tenant.fyi's raw search JSON
(`GET /api/tenants?q=<name>`) and saves it as
`recon/<project>/tenant/tenant-search-<name>.json`. Log item 15 `done`
(`--tool tenant.fyi --target "<org name>" --outputs <that file> --count <tenants
returned>`). Network / 429 failure: same 60 s single re-run as above, then
`not-performed` and item 16 `not-performed` with reason "tenant search failed".

### 16. Re-run on each matching tenant

A tenant **matches** when its name, lower-cased and without punctuation and
legal suffixes, equals the org name or starts with it. Tenants already
enumerated in this run are left out. Every other returned tenant is not run;
name them in the item 15 ledger entry (`--reason "left out: <names>"`) and in the
final report so the operator can decide later.

For each matching tenant, 2 s apart:

- Primary: take one domain the search entry lists for that tenant and run items
  6-14 on it:
  `python3 <skill-dir>/scripts/tenant_domains.py <tenant-domain> --project <project> --include-inactive`
- Fallback (the entry lists no domain, or the domain run failed or resolved to a
  different tenant ID):
  `python3 <skill-dir>/scripts/tenant_domains.py --tenant-id <tenant-id> --project <project> --include-inactive`

Both attempts are logged. Each tenant gets its own entries for items 6-14
(`--target <tenant-domain or tenant-id>`), including its own shared-tenant check
and hand-off decision, plus one item 16 entry (`--step "16 other tenant
<tenant name>"`, `--outputs` its JSON file). Owned apexes are added to the same
`apexes-owned.txt`. No matching tenant besides the seed's: log item 16
`not-performed` with reason "no other tenant matches '<org name>'".

### 17. Final report

Give the user, in this order:

1. The JSON of the seed run (and of each extra tenant). "Managed apex domains"
   means the `managed_apex_domains` array; `federated_apex_domains` are owned by
   the same org and are usually in scope too, so always list them.
2. A two-or-three line summary: tenant name and ID, how many apex domains
   (managed vs federated, former), anything surprising (tenant name mismatch,
   shared tenant, an STS host, heuristic PSL), other tenants found and which
   were left out.
3. The file paths the script printed to stderr (`[+] wrote ...`).
4. The table **Performed / Not performed**, built from this skill's entries in
   `recon/<project>/run-ledger.jsonl`, one row per ledger entry:

   | Step | Target | Tool / technique | Status | Count | Reason / install attempt |
   |---|---|---|---|---|---|

   It lists every item 1-18 and every source (python, publicsuffix.org,
   tenant.fyi domain lookup, apex retry, tenant pull, PSL classification,
   sign-in fetch, file writes, shared-tenant check, hand-off, STS record, tenant
   search, each extra tenant).
5. The hand-off:
   - re-run the `apex-discovery` merge so `recon/<project>/tenant/apexes-owned.txt`
     lands in `recon/<project>/apex/apexes-all-owned.txt`;
   - then `subdomain-orchestrator` once per owned apex (one run per line of the
     merged list);
   - then `asn-recon` with the new apexes as `--seed <apex1>,<apex2>`, and
     `recon-acquisition-search` with the tenant name to cross-check ownership (it
     takes a company name, not the apex file).

Log item 17 `done` (`--tool operator`).

### 18. Ledger check

Read `recon/<project>/run-ledger.jsonl` and confirm there is an entry for every
item 1-17 for the seed, for items 6-14 and 16 for every extra tenant, and for
each source named above. Add any missing entry now with its true status. Repeat
every `failed` / `not-performed` entry to the user as a list (step, tool,
reason, install attempt). Then log item 18 `done` (`--tool ledger.py --outputs
recon/<project>/run-ledger.jsonl --count <entries of this skill>`).

## Output format

Example (documentation-reserved values; lists shortened, the counts refer to
the full lists):

```json
{
  "query": "example.com",
  "query_apex": "example.com",
  "generated": "2026-11-10",
  "source": "tenant.fyi",
  "in_tenant": true,
  "looked_up": "example.com",
  "tenant_id": "00000000-0000-0000-0000-000000000000",
  "tenant_name": "Example Corp",
  "tenant_names": ["Example Corp"],
  "tenant_active": true,
  "shared_tenant": false,
  "tenant_domain_count": 19,
  "apex_domain_count": 11,
  "managed_apex_domains": ["example.com", "example.org"],
  "federated_apex_domains": ["example.net"],
  "apex_domains": [
    { "domain": "example.com", "sign_in": "Managed", "sts": null, "active": true, "status": "active", "verdict": "OWNED" },
    { "domain": "example.net", "sign_in": "Federated", "sts": "sts.example.net", "active": true, "status": "active", "verdict": "OWNED" }
  ],
  "subdomains_in_tenant": ["ext.example.com", "service.example.com"],
  "onmicrosoft_domains": ["examplecorp.onmicrosoft.com"],
  "inactive_domains_skipped": 0,
  "sign_in_failed_domains": 0,
  "psl": "publicsuffix.org (ICANN section)"
}
```

Field rules:

- `query_apex`: registrable apex of `query` (`null` for a `--tenant-id` run, where
  `query` is the tenant ID and `looked_up` is `null`).
- `managed_apex_domains` / `federated_apex_domains`: flat lists of **active**
  apexes by sign-in type. `apex_domains` is the detailed list (all sign-in
  types; former domains included because of `--include-inactive`).
- `verdict`: package verdict label (OWNED / LIKELY / PARKED / UNRELATED). The
  script assigns `OWNED` (active in the tenant) and `LIKELY` (former, or any
  apex of a `--shared-tenant` run); you mark `UNRELATED` in the report for
  apexes of a shared tenant that are clearly someone else's, and `PARKED` if a
  later check shows the domain is parked.
- `sign_in`: `Managed` (users authenticate at Microsoft), `Federated`
  (redirected to the IdP named in `sts`), or `null` if tenant.fyi has no value.
- `sign_in_failed_domains`: apexes whose sign-in request failed (their `sign_in`
  is `null`).
- `subdomains_in_tenant`: tenant-verified hostnames that are not apexes. Not
  part of the apex answer, but they are confirmed names worth keeping.
- `onmicrosoft_domains`: the tenant's Microsoft-issued names; the prefix is the
  tenant's short name (useful for SharePoint/Teams URL guessing).
- `inactive_domains_skipped`: 0 on a run of this skill (former domains are
  included).
- `in_tenant: false`: the domain is not in any tenant tenant.fyi knows of;
  `lookup_status` (and `live_check`, if tenant.fyi ran one) say why, and the
  domain lists are empty.
- `psl`: whether apex detection used the real Public Suffix List or the
  heuristic fallback; treat apex/subdomain splits with care in the latter case.

## Accuracy & scope rules

- **Snapshot, not live truth.** tenant.fyi's data comes from crawled domain lists
  and past Microsoft responses. A tenant can hold domains the crawl never saw, so
  absence proves nothing; and a listed domain may have lapsed since. Say in the
  report that current ownership (WHOIS / DNS) is confirmed by `apex-discovery`.
- **Same tenant does not always mean same legal owner.** MSPs, resellers, and
  shared "hosting" tenants put unrelated customers' domains in one tenant. Item
  12 decides this; a shared tenant is never presented as the target's assets and
  its apexes stay out of `apexes-owned.txt` (item 13).
- **Be gentle with the API.** Limits: 50 requests / 10 s per IP (429 beyond
  that; the script waits and retries), and 300 live checks a day for domains not
  yet in the database. One run is about 3 requests for a typical tenant. Keep the
  2 s gap between tenant runs in item 16.
- This skill does not establish that any domain is in program scope or that
  testing it is authorized. Tell the user to confirm scope before acting on the
  new apexes.
