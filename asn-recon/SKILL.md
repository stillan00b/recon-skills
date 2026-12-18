---
name: asn-recon
description: ASN and IP-range reconnaissance. From a company name (plus aliases, acquired entities, owned apex domains, scope description and known ASNs), find the ASNs the organization really owns and turn them into scan-ready CIDR lists and JSON. Discovers candidates via bgp.he.net, RIPEstat name search, seed-domain resolution and asnmap, corroborates each one (RIPE holder, RDAP, PeeringDB, CAIDA AS Rank), applies a written conservative ownership rule without waiting for a human, never range-scans shared cloud/CDN ASNs, then pulls announced prefixes from RIPEstat with a RADB fallback. Writes recon/<project>/asn/cidrs.txt (IPv4), cidrs-v6.txt and asns-for-review.tsv for cert-recon and host discovery. Use for authorized recon and bug bounty scope expansion whenever the user asks for a target's ASNs, AS numbers, BGP netblocks, owned IP ranges or IP space, wants to convert an ASN to CIDRs, or says "ASN recon" / "recon ASNs for X".
---

## Checklist

Work through these in order; every item is performed on every run and each names the file it produces in `<outdir>` (default `recon/<project>/asn`).

- [ ] 1. Prerequisites and auto-install: Python 3.8+, `scripts/asn_recon.py --help` runs, Go, `asnmap` (install it when missing), `PDCP_API_KEY` set, HTTPS to `stat.ripe.net` answers.
- [ ] 2. Target and authorization: an organization name was given and the user stated the work is authorized (the only two stop conditions).
- [ ] 3. Resolve the target: legal name, former names, acquired entities (from `recon/<project>/acq/*-acquisitions.json` when it exists), scope description, known ASNs, `<project>` -> `<outdir>/names.txt`.
- [ ] 4. Suggest ASNs from model knowledge and from web search ("<name> ASN" for the name and every alias) -> `<outdir>/suggested-asns.txt`.
- [ ] 5. Discover candidates (`auto`): bgp.he.net name search, RIPEstat searchcomplete, seed apexes from `recon/<project>/apex/apexes-all-owned.txt` (DNS -> RIPEstat network-info), known + suggested ASNs, asnmap (`-org`, `-d`) -> `<slug>-asn-candidates.json`.
- [ ] 6. Corroborate every candidate (`auto`): RIPEstat as-overview holder, RDAP registrant, PeeringDB, CAIDA AS Rank, bgp.he.net AS page.
- [ ] 7. Apply the ownership rule (`auto`): verdict OWNED / LIKELY / SHARED / UNRELATED per ASN; everything that is not OWNED -> `asns-for-review.tsv` with its reason.
- [ ] 8. Build the OWNED ASNs (`auto`): RIPEstat announced prefixes -> `<slug>-asns.json`, `<slug>-targets.txt`, `cidrs.txt`, `cidrs-v6.txt`, `skipped-prefixes.tsv`.
- [ ] 9. RADB fallback (`auto`): route objects from `whois.radb.net` for every ASN that returned no prefixes.
- [ ] 10. Expand IPv4 (`auto`): flat address list `<slug>-ips.txt` when the collapsed IPv4 total is at most `--max-expand` (262144); above that it is logged not-performed.
- [ ] 11. Review `skipped-prefixes.tsv` and `asns-for-review.tsv` -> `<outdir>/review-notes.md`; re-run `auto` once with a new `--alias` when the rule in step 11 allows it.
- [ ] 12. Final report with the Performed / Not performed table; hand `cidrs.txt` / `cidrs-v6.txt` to cert-recon and host discovery.
- [ ] 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user.

## Execution rules (mandatory)

- Every step, source and tool in the checklist is performed on every run. Nothing is left out by choice.
- A step is conditional only on an objective input fact named in the step (for example "no ASN returned zero prefixes"); when that fact blocks it, it is logged `not-performed` with the reason.
- Missing or broken tool: install it without asking (Prerequisites, column "Auto-install"), re-run its version check, retry the step.
- Still failing (install failed, key not set, service down, step errored): write a ledger entry `not-performed` or `failed` with the concrete reason and the install attempt, tell the user at once in one line, and continue with the next step. The run never stops for this:
  `NOT PERFORMED: asn-recon / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`
- No waiting for a human: ownership is decided by the written rule in step 7; whatever the rule leaves out goes to `asns-for-review.tsv` and the ledger for the operator to decide later.
- Scope safety: this skill sends no packets to the discovered ranges. SHARED ASNs and ASNs that are not OWNED are never written to a scan file.
- Ledger: one entry per checklist step and one per tool / source inside a step, `--step` starting with the checklist number. `asn_recon.py` writes the entries for steps 5-10 itself (one per source); write the entries for steps 1-4 and 11-13 with:
  ```
  python3 scripts/ledger.py --project-dir recon/<project> --skill asn-recon --target "<name>" --step "<N> <short name>" --tool <tool> --status done|done-after-install|failed|not-performed [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  `done` requires the output file to exist (pass `--outputs` and `--count`); a source that ran and found nothing is `done` with `--count 0`.
- The only two stop conditions: no target given, or the work is not authorized / not in scope.

## What this does

Given a target organization, find the **Autonomous System Numbers (ASNs)** it
controls and the **IP prefixes** those ASNs announce, so the ranges can be fed to
a port scanner (`nmap -iL` / `masscan -iL`), to host discovery (naabu/httpx) or to
[cert-recon](../cert-recon/SKILL.md) for certificate harvesting. This is the IP
layer of horizontal recon: an org's own ASNs are the netblocks it registered and
routes, which usually hold infrastructure that never shows up in DNS enumeration.

Engine: `scripts/asn_recon.py` (Python 3, standard library only, identical on
Linux, macOS and Windows). Run every command from the skill folder. On Windows
use `python` (or `py -3`) instead of `python3`; the arguments are the same in
bash and PowerShell.

**Output location.** Everything is written to `recon/<project>/asn` (relative to
the current directory), where `<project>` is `--project` or, if omitted, the slug
of the target name. An explicit `--out <outdir>` always wins; use the same
`<project>` as the other recon skills so the files land next to theirs. The
ledger (`run-ledger.jsonl`, `RUN-LOG.md`) goes to the parent of `<outdir>`
(`recon/<project>`), or to `--project-dir` when given.

### Place in the funnel

1. [recon-acquisition-search](../recon-acquisition-search/SKILL.md) (corporate
   entities bought + their domains)
2. [apex-discovery](../apex-discovery/SKILL.md) (brand/TLD variants,
   registrar/WHOIS/DNS checks, and consolidation of every
   `recon/<project>/*/apexes-owned.txt` into
   `recon/<project>/apex/apexes-all-owned.txt`)
3. Pivots that find more apexes/IP space: reverse-whois-recon, cert-recon,
   **asn-recon (this skill)**, recon-tenant-domains (re-run the apex-discovery
   merge after them)
4. [subdomain-orchestrator](../subdomain-orchestrator/SKILL.md) once per owned
   apex (drives subdomain-passive, subdomain-brute, subdomain-permutations,
   subdomain-prober)
5. [asm-report](../asm-report/SKILL.md) reads `recon/<project>/`

asn-recon produces IP space, not apexes: it writes `cidrs.txt` (IPv4) and
`cidrs-v6.txt` in `recon/<project>/asn`, which cert-recon consumes to harvest
certificate names (and so new apexes) from the owned ranges.

## Prerequisites

Run each check; when it fails run the auto-install for the OS, re-run the check, then log the result under step 1 (one ledger entry per row, `--tool` = the row's name, `--install "<cmd> -> <result>"` when an install was tried).

| Need | Check | Auto-install (per OS) | If it still fails |
|------|-------|-----------------------|-------------------|
| Python 3.8+ | `python3 --version` (Windows: `python --version` or `py -3 --version`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements` (then `scoop install python`, then `choco install -y python`). macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`) | Tell the user, continue. Lost: every step of this skill (engine and `ledger.py` both need Python); append the not-performed line to `recon/<project>/RUN-LOG.md` by hand. |
| `asn_recon.py` runs | `python3 scripts/asn_recon.py --help` exits 0 | none (standard library only); a failure means the Python above is broken: reinstall it | Log not-performed with reason, tell the user, continue. Lost: steps 5-10. |
| Go (builds asnmap) | `go version` | Windows: `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements`. macOS: `brew install go`. Linux: `sudo -n apt-get install -y golang-go` (or dnf / pacman), else `curl -fsSL https://go.dev/dl/go1.23.4.linux-amd64.tar.gz \| tar -xz -C "$HOME"` and use `$HOME/go/bin/go` | Log not-performed with reason, tell the user, continue with the prebuilt asnmap binary in the next row. |
| asnmap (ProjectDiscovery) | `asnmap -version` (or `"$(go env GOPATH)/bin/asnmap" -version`) | `go install -v github.com/projectdiscovery/asnmap/cmd/asnmap@latest`, then use `$(go env GOPATH)/bin/asnmap`. If Go is unavailable: download the `asnmap_<version>_<os>_<arch>.zip` asset from `https://github.com/projectdiscovery/asnmap/releases/latest` and unzip it into `recon/<project>/.tools/` (bash: `curl -fsSL -o asnmap.zip "<asset url>" && unzip -o asnmap.zip -d recon/<project>/.tools`; PowerShell: `Invoke-WebRequest "<asset url>" -OutFile asnmap.zip; Expand-Archive asnmap.zip recon/<project>/.tools -Force`). The script looks in `ASNMAP_BIN`, `PATH`, `GOPATH/bin`, `~/go/bin`, `recon/<project>/.tools`, `~/.local/bin` | Log not-performed with reason, tell the user, continue. Lost: the asnmap candidate source (bgp.he.net, RIPEstat and seeds still run). |
| `PDCP_API_KEY` (asnmap needs it) | bash: `[ -n "$PDCP_API_KEY" ] && echo set`; PowerShell: `if ($env:PDCP_API_KEY) { 'set' }` | none: a key cannot be installed | Log asnmap not-performed with reason `PDCP_API_KEY not set`; tell the user a free key comes from `https://cloud.projectdiscovery.io` (API key page) and is exported as `PDCP_API_KEY`; continue. Lost: the asnmap candidate source. |
| HTTPS to `stat.ripe.net` (RIPEstat, keyless) | `python3 -c "import urllib.request as u;print(u.urlopen('https://stat.ripe.net/data/as-overview/data.json?resource=AS3333',timeout=15).status)"` prints `200` (same command in bash and PowerShell) | none (network service) | Log failed with reason, tell the user, continue: the script still runs and logs each RIPEstat lookup as failed. Lost: holders and prefixes, so the output files are written empty. |
| HTTPS to `bgp.he.net`, `rdap.org`, `www.peeringdb.com`, `api.asrank.caida.org` | checked by the script itself in steps 5-6 (one ledger entry per service) | none (network services) | Logged by the script as failed with reason; tell the user, continue. Lost: that discovery source or that piece of holder evidence (fewer OWNED verdicts, more LIKELY). |
| TCP/43 to `whois.radb.net` | checked by the script in step 9 (raw socket, no `whois` client needed) | none (network service) | Logged by the script as failed; tell the user, continue. Lost: prefixes of ASNs that announce nothing. |
| DNS resolution | checked by the script in step 5 (seed apexes) | none | Unresolvable seeds are warned; when none resolves the source is logged not-performed. Lost: seed-derived candidates. |
| Web search tool (step 4) | the agent has a web search / fetch tool | none | Log `4 suggest ASNs` / `web-search` not-performed with reason, tell the user, continue. Lost: web-suggested ASNs (model knowledge still used). |

No wordlists or resolvers are needed.

## Inputs

```
Name:              Example Corp                (required; legal/operating name)
Aliases:           "Example Holdings", "AcquiredCo"   (--alias, repeatable: former/legal names and acquired entities)
Apexes:            recon/<project>/apex/apexes-all-owned.txt   (read automatically when it exists; --seed / --seed-file add more)
Scope description: "fintech, own datacenters in US/EU, employee VPN"   (steers step 4)
Known ASNs:        AS64496                      (--seed-asns; suggested ones come from <outdir>/suggested-asns.txt)
Project:           <project>                    (--project, default = slug of Name)
Output dir:        <outdir>                     (--out, default recon/<project>/asn; created if missing)
```

Inputs the user did not supply are not asked for: the step that needs them runs
with what exists and logs the missing input as the reason.

## The core gotcha: name is not owner

One name string matches many unrelated organizations in ASN descriptions.
Searching `Tesla` returns the carmaker **and** a Belgrade airport ("Nikola
Tesla"), Argentine and Russian telcos, "Ericsson Nikola Tesla", and a "TESLATEL"
ISP, none owned by the car manufacturer. Meanwhile the real target also hides
under names that don't contain the word at all: an ASN registered by a company
the target later acquired keeps the acquired company's name as its holder.
**Never ship an ASN list straight from a name match.** That is why every
candidate is corroborated (step 6) and passed through the ownership rule
(step 7) before anything is built, and why acquired entities are passed as
`--alias`.

## Workflow

### 1. Prerequisites and auto-install

Run every check in the Prerequisites table, auto-install what is missing, and
write one ledger entry per row (`--step "1 prerequisites"`, `--tool python` /
`asn_recon.py` / `go` / `asnmap` / `PDCP_API_KEY` / `ripestat-reachability`).
A row that needed an install and then passed is `done-after-install`.

### 2. Target and authorization

A target organization name must be present and the user must have stated that
the work is authorized (bug bounty program, pentest engagement, own
organization). If either is missing, stop and ask: these are the only stop
conditions. Otherwise log `--step "2 target and authorization" --status done`
and continue. ASN ownership is not engagement scope: this skill only maps IP
space, it does not scan it.

### 3. Resolve the target

Collect, without asking for what was not supplied:

- the operating / legal name and former names;
- acquired entities: every company name in
  `recon/<project>/acq/*-acquisitions.json` when that file exists (written by
  [recon-acquisition-search](../recon-acquisition-search/SKILL.md)), plus any
  the user named;
- the scope description and known ASNs from the user's request;
- `<project>` (default: slug of the name).

If the name is shared by several real companies, pick the one that matches the
supplied apexes / scope description and record that assumption in the ledger
`--reason` and in the final report. Write `<outdir>/names.txt`: one name per
line as `<name>  # primary | former name | acquired entity, <where it came from>`.
Every line other than the primary becomes an `--alias` in step 5. Ledger:
`--step "3 resolve target" --tool names.txt --outputs <outdir>/names.txt --count <names>`;
when the acquisitions file does not exist add an entry `--tool acquisitions-json
--status not-performed --reason "recon/<project>/acq/*-acquisitions.json does not exist"`.

### 4. Suggest ASNs (model knowledge + web search)

Two techniques, both performed, each with its own ledger entry
(`--step "4 suggest ASNs"`, `--tool model-knowledge` and `--tool web-search`):

- **Model knowledge:** list the ASNs you know for the name and every alias,
  steered by the scope description (the org's own corporate / datacenter
  networks, not its cloud providers).
- **Web search:** search `"<name>" ASN`, `"<name>" site:bgp.he.net` and
  `"<name>" site:peeringdb.com` for the name and every alias and take the AS
  numbers named in the results.

Write every suggested number to `<outdir>/suggested-asns.txt`, one per line as
`AS<n>  # <where it came from>`; create the file even when it is empty
(`--count 0`). The script reads this file automatically and treats the numbers
as candidates only: they pass the same corroboration and ownership rule as
every other candidate.

### 5-10. Run the engine

One command performs steps 5 to 10 and writes their ledger entries:

```
python3 scripts/asn_recon.py auto "<name>" --project <project> --alias "<former name>" --alias "<acquired entity>" --seed-asns <AS1>,<AS2>
```

Pass every non-primary line of `names.txt` as its own `--alias` and the user's
known ASNs as `--seed-asns`. The script picks up
`recon/<project>/apex/apexes-all-owned.txt` and `<outdir>/suggested-asns.txt`
by itself when they exist. Flags (all checked against `--help`):

| Flag | Meaning |
|------|---------|
| `--project <project>` | project folder under `recon/` (default: slug of the name) |
| `--out <outdir>` | output directory (default `recon/<project>/asn`) |
| `--project-dir <dir>` | folder holding the ledger and `apex/` (default: parent of `<outdir>`) |
| `--alias "<name>"` | repeatable; former/legal name or acquired entity, searched and matched like the name |
| `--seed <apex1>,<apex2>` | extra seed apexes on top of the seed file |
| `--seed-file <file>` | seed apex file (default `<project-dir>/apex/apexes-all-owned.txt`) |
| `--max-seeds <n>` | seed apexes looked up (default 300); the number left out is written to the ledger |
| `--seed-asns <AS1>,<AS2>` | known ASNs |
| `--seed-asns-file <file>` | suggested ASN file (default `<outdir>/suggested-asns.txt`) |
| `--max-hosts <n>` | IPv4 prefixes wider than this go to `skipped-prefixes.tsv` (default 65536) |
| `--max-expand <n>` | size limit for the flat IPv4 list (default 262144) |
| `--cidrs-name <file>` | name of the IPv4 hand-off file (default `cidrs.txt`; change it only when the consumer is told the new name) |

The script prints one `[ledger] ...` line per entry it wrote and one
`NOT PERFORMED: ...` line per failed / not-performed entry: relay each of those
lines to the user (add `; install tried: <cmd> -> <result>` from step 1 for
asnmap) and continue.

If `auto` itself crashes or is interrupted, it logs `failed` with the error;
re-run `auto` once. If it fails again, run the stages separately as the
fallback and log both attempts: `python3 scripts/asn_recon.py discover "<name>"
...same flags...` (steps 5-7), then `python3 scripts/asn_recon.py build "<name>"
--project <project>` (steps 8-10; with no `--asns` it builds exactly the OWNED
ASNs from the candidates file). `build` also takes `--asns <AS1>,<AS2>`,
`--justify "<AS>=<reason>"` and `--candidates <file>`; `--asns` is for an
operator who has reviewed `asns-for-review.tsv` and for skills that already
hold a registry-confirmed list. The agent never passes a LIKELY, SHARED or
UNRELATED ASN to `--asns`.

#### 5. Discover candidates

Sources, unioned, run for the name and every `--alias`; each has its own ledger
entry under `5 discover`:

- `bgp.he.net-search`: bgp.he.net freeform name search.
- `ripestat-searchcomplete`: RIPEstat fuzzy name search.
- `seed-apexes`: each apex is resolved (up to 3 IPv4 addresses) and RIPEstat
  `network-info` reports the announcing ASN, labelled `seed:<domain> (<ip>)`.
  These usually point at the CDN or host in front of the site, so expect them
  to come back SHARED. Not-performed only when no seed file exists and no
  `--seed` was given, or when no seed resolves.
- `known-asns`: `--seed-asns` plus `suggested-asns.txt`, labelled `seed-asn`.
- `asnmap`: `asnmap -org "<name>" -json -silent` per name and
  `asnmap -d <apexes> -json -silent` for the seeds, labelled `asnmap-org` /
  `asnmap-domain`. Not-performed when `PDCP_API_KEY` is not set or the binary
  could not be installed.

Output: `<outdir>/<slug>-asn-candidates.json`.

#### 6. Corroborate every candidate

Per candidate, each source with its own ledger entry under `6 corroborate`:

- `ripestat-as-overview`: the RIPE holder string (`HANDLE - Org Name`) and the
  `announced` flag.
- `rdap`: `https://rdap.org/autnum/<n>` (redirects to the responsible RIR); the
  AS name and the registrant organization.
- `peeringdb`: the network's self-declared name and aka (`/api/net?asn__in=`).
- `caida-asrank`: organization name, AS name and country from
  `api.asrank.caida.org`.
- `bgp.he.net-as-page`: the description from `bgp.he.net/AS<n>` for candidates
  the name search did not already describe.

A source that fails three times in a row is not queried again in that run; the
entry says how many lookups failed. All evidence is stored per candidate in the
candidates JSON, together with a `shared` flag.

#### 7. Ownership rule

The script applies this rule to every candidate; nobody is asked:

1. **SHARED**: any holder / description matches the shared-infrastructure list
   (AWS/Amazon, Google, Microsoft/Azure, Cloudflare, Akamai, Fastly,
   DigitalOcean, Linode, OVH, Hetzner, Oracle, Alibaba, Tencent, Leaseweb,
   Rackspace, Equinix, Vultr, Imperva/Incapsula, Zscaler and similar hosting /
   CDN providers). Never range-scanned, never built: range-scanning them means
   scanning other tenants. There is no override flag.
2. **OWNED**: an authoritative org name (the org part of the RIPEstat holder, an
   RDAP registrant, or the CAIDA AS Rank organization, which is derived from RIR
   WHOIS) **equals** the target name or an alias after normalisation (case,
   punctuation, parenthesised text and trailing legal forms such as Inc / LLC /
   Ltd / GmbH removed). Only OWNED ASNs are built.
3. **LIKELY**: only a non-authoritative name equals the target (AS handle,
   PeeringDB, bgp.he.net description, asnmap), or a name contains the target as
   whole words without being equal (`Example Corp Australia`), or no holder
   data could be retrieved. Not built.
4. **UNRELATED**: nothing matches (`TESLATEL SRL` for `Tesla`), including
   operator-supplied and suggested ASNs whose holder does not match. Not built.

Every LIKELY, SHARED and UNRELATED ASN is written to
`<outdir>/asns-for-review.tsv` (`asn  verdict  reason  ripe_holder
rdap_registrants  caida_org  peeringdb_name  he_description  country  sources`)
and listed in the `7 ownership rule` / `asns-for-review.tsv` ledger entry, so
the operator can decide later. The run continues.

#### 8. Build

For each OWNED ASN the script pulls the **announced prefixes** from RIPEstat,
splits IPv4 from IPv6, moves IPv4 prefixes wider than `--max-hosts` (65536
addresses; almost never a single org's scannable estate) to
`skipped-prefixes.tsv`, and collapses overlaps across ASNs for an accurate
total. Files in `<outdir>`, written on every run (empty when no ASN is OWNED):

- `<slug>-asns.json`: the structured result (schema below).
- `<slug>-targets.txt`: one IPv4 CIDR per line, deduped and collapsed. **The
  scan-ready file**: `nmap -iL <slug>-targets.txt` or `masscan -iL <slug>-targets.txt`.
- `cidrs.txt`: identical content to `<slug>-targets.txt`; this fixed name is the
  input contract for [cert-recon](../cert-recon/SKILL.md).
- `cidrs-v6.txt`: IPv6 prefixes, kept separate and never mixed into IPv4 scan
  files (enumerating an IPv6 prefix address-by-address does not terminate).
- `skipped-prefixes.tsv`: `asn  prefix  hosts  reason` for every over-wide
  prefix (also in the JSON as `skipped_prefixes`); reviewed in step 11.

#### 9. RADB fallback

Objective trigger: an ASN returned no prefixes from RIPEstat (or the RIPEstat
prefix lookup failed). For each such ASN the script queries RADB route objects
(`-i origin AS<n>` on `whois.radb.net:43`). Those are registered routes, not
necessarily announced, so the ASN record says `"prefix_source": "radb"` and the
report calls it lower confidence. When every built ASN returned prefixes the
entry is `not-performed` with exactly that reason.

#### 10. Expand IPv4

The flat address list `<slug>-ips.txt` is written on every run in which the
collapsed IPv4 total is at most `--max-expand` (default 262144 addresses, about
4 MB of text). Above the limit the list is not written: the JSON carries
`"expanded": false` plus `expand_note`, the ledger entry is `not-performed`
with the totals as the reason, and consumers scan the CIDR files directly
(scanners expand CIDRs themselves).

### 11. Review skipped prefixes and the review list

Read `skipped-prefixes.tsv`, `asns-for-review.tsv` and the `asns` array of
`<slug>-asns.json`, then write `<outdir>/review-notes.md` with:

- every skipped over-wide prefix: its ASN and size, marked "not in cidrs.txt;
  verify ownership and scope before scanning";
- every SHARED ASN: "hosting relationship; do not range-scan";
- every LIKELY ASN: its reason and the evidence that would settle it;
- every OWNED ASN whose prefixes are `prefix_source: radb` (lower confidence) or
  whose holder evidence points at third-party hosting: "verify ownership".

**Alias rule (applied once):** when a LIKELY ASN's authoritative holder name is
itself a documented legal name, former name or acquired entity of the target
(it is in `names.txt` under a different spelling, in the acquisitions JSON, or
in the user's request), add that exact holder name as `--alias` and re-run
`auto` one time; log the re-run as `--step "11 review" --tool alias-rerun`.
A name that is not documented in one of those places is never added: the ASN
stays in `asns-for-review.tsv`. When no LIKELY ASN qualifies, log
`alias-rerun` as `not-performed` with reason "no LIKELY ASN has a documented
alias". Ledger: `--step "11 review" --tool review-notes.md --outputs
<outdir>/review-notes.md --count <items>`.

### 12. Final report and hand-off

Print the block in "Final report" below, including the Performed / Not
performed table read from the ledger, and name `cidrs.txt` / `cidrs-v6.txt` as
the input for cert-recon and host discovery. If cert-recon then finds new
apexes, the apex-discovery merge is re-run. Ledger: `--step "12 final report"`.

### 13. Ledger check

List this skill's ledger entries:

```
python3 -c "import json,sys;[print(e['step'],'|',e['tool'],'|',e['status'],'|',e['reason']) for e in map(json.loads,open(sys.argv[1])) if e['skill']=='asn-recon']" recon/<project>/run-ledger.jsonl
```

(same command in bash and PowerShell). Confirm there is an entry for every
checklist step 1-13 and for every tool / source named in steps 1, 3, 4, 5, 6,
7, 8, 9, 10 and 11; write any that is missing. Report every `failed` and
`not-performed` entry to the user, then log `--step "13 ledger check"`.

## Output format

```json
{
  "target": "Example Corp",
  "generated": "2026-11-10",
  "source": "bgp.he.net + RIPEstat + asnmap (discovery), RIPEstat/RDAP/CAIDA/PeeringDB (holder), RIPEstat announced prefixes + RADB fallback",
  "asn_count": 1,
  "ipv4_prefix_count": 3,
  "ipv4_address_count_total": 768,
  "max_hosts_per_prefix": 65536,
  "skipped_prefixes": [],
  "asns": [
    {
      "asn": "AS64496",
      "asn_number": 64496,
      "holder": "EXAMPLECORP - Example Corp, Inc.",
      "announced": true,
      "shared": false,
      "source": "bgp.he.net, ripestat-search",
      "justification": "RIPEstat holder 'Example Corp, Inc.' equals 'Example Corp'",
      "prefix_source": "ripestat",
      "ipv4_prefix_count": 3,
      "ipv4_address_count": 768,
      "ipv4_prefixes": [
        { "prefix": "192.0.2.0/24", "num_addresses": 256 },
        { "prefix": "198.51.100.0/24", "num_addresses": 256 },
        { "prefix": "203.0.113.0/24", "num_addresses": 256 }
      ],
      "ipv6_prefix_count": 1
    }
  ],
  "max_expand": 262144,
  "expanded": true,
  "ipv4_address_file": "example-corp-ips.txt",
  "attribution": "rule-confirmed (authoritative holder name equals target or alias)"
}
```

Field rules:

- `asn` / `asn_number`: the AS, with and without the `AS` prefix.
- `holder`: the authoritative RIPE registry holder; this is the ownership
  evidence, keep it in the output.
- `announced`: whether the ASN currently announces any routes. `false` with zero
  prefixes means registered but routing nothing right now.
- `shared`: holder/description matches the shared-infra list. A SHARED ASN
  passed to `build --asns` carries `excluded: true` and `excluded_reason`,
  contributes no prefixes and is added to `asns-for-review.tsv`.
- `source`: how the ASN was found (`bgp.he.net`, `ripestat-search`,
  `seed:<domain> (<ip>)`, `seed-asn`, `asnmap-org`, `asnmap-domain`, or
  `user-supplied`). `justification`: the ownership-rule reason (or `--justify`).
- `prefix_source`: `ripestat`, `radb` (fallback) or `none`.
- `ipv4_prefixes`: IPv4 only, deduped and sorted, excluding over-wide prefixes
  (those are in `skipped_prefixes`). IPv6 is counted in `ipv6_prefix_count` and
  written only to `cidrs-v6.txt`. `ipv4_address_count_total` collapses overlaps
  across ASNs so it is not double-counted.
- `expanded`: `true` with `ipv4_address_file` (the flat list lives in that file,
  not in the JSON), or `false` with `expand_note`.
- `attribution`: `rule-confirmed ...` for `auto`, `caller-supplied ASN list`
  for `build --asns`.

The candidates file `<slug>-asn-candidates.json` holds, per candidate, all
corroboration evidence (`ripe_holder`, `rdap_name`, `rdap_registrants`,
`caida_org`, `caida_as_name`, `country`, `peeringdb_name`, `peeringdb_aka`,
`he_description`, `asnmap_name`, `sources`, `ripe_fuzzy_only`, `shared`) plus
`verdict` and `reason`.

## Accuracy and scope rules

- **Only OWNED ASNs reach a scan file.** An ASN whose authoritative holder could
  not be tied to the target or an alias is never emitted; it is in
  `asns-for-review.tsv`.
- **ASN ownership is not engagement scope.** Active scanning of `cidrs.txt` /
  `<slug>-targets.txt` belongs to the consuming skill, which scans only ranges
  confirmed in program scope and logs the rest as not-performed with reason
  "scope not confirmed for <range>". Ranges that turn out to be third-party
  hosting are flagged "verify ownership" in `review-notes.md`.
- **Announced prefixes are a point-in-time view** of what the ASN routes today,
  not every block it was allocated; unannounced allocations do not appear
  (the RADB fallback surfaces some registered routes).
- A `bgp.he.net-search` count of 0 next to a non-zero RIPEstat count usually
  means bgp.he.net served a bot challenge; say so in the report.
- Identical HTTP lookups are cached within a run; a source that is down is
  logged and the run continues on the others.

## Final report

After step 11, give the user this block (fill from the JSON, the console output
and the ledger):

```
=== ASN Recon Complete ===
Target: <name>    Aliases: <n>    Attribution: rule-confirmed
Candidates: <n> (bgp.he.net <n>, RIPEstat search <n>, seed apexes <n>, known + suggested ASNs <n>, asnmap <n>)
OWNED: <n>   LIKELY: <n>   SHARED (never range-scanned): <n>   UNRELATED: <n>
IPv4 CIDRs: <n>  (~<n> addresses, overlaps collapsed)   IPv6 prefixes: <n>   Skipped over-wide: <n>
Flat IPv4 list: <outdir>/<slug>-ips.txt (<n> addresses) | not written (<total> > <max-expand>)

OWNED ASNs:
  AS64496  Example Corp        (bgp.he.net; RIPEstat holder equals target; prefixes: ripestat)
  AS64497  AcquiredCo Ltd      (seed-asn; RDAP registrant equals alias "AcquiredCo"; prefixes: radb, lower confidence)

Left for operator review (asns-for-review.tsv): <ASN verdict reason, one per line>
Assumptions: <entity picked for an ambiguous name, alias re-run in step 11>
Scan file: <outdir>/<slug>-targets.txt   (cert-recon input: <outdir>/cidrs.txt, IPv6: <outdir>/cidrs-v6.txt)
Review notes: <outdir>/review-notes.md
```

Then the table **Performed / Not performed**, one row per ledger entry of this
skill (every step and every tool / source), taken from
`recon/<project>/run-ledger.jsonl`:

```
| Step | Tool / source | Status | Count | Reason / install attempt |
|------|---------------|--------|-------|--------------------------|
| 1 prerequisites | asnmap | done-after-install | - | go install -v ...asnmap@latest -> ok |
| 5 discover | bgp.he.net-search | done | 4 | |
| 5 discover | asnmap | not-performed | - | PDCP_API_KEY not set |
| 9 RADB fallback | radb-whois | not-performed | - | every built ASN returned prefixes from RIPEstat |
| ... | | | | |
```

## Chaining

- Input from [recon-acquisition-search](../recon-acquisition-search/SKILL.md)
  (acquired entities to pass as `--alias`, from `recon/<project>/acq`) and
  [apex-discovery](../apex-discovery/SKILL.md) (consolidated owned apexes in
  `recon/<project>/apex/apexes-all-owned.txt`, read as seeds).
- Output `recon/<project>/asn/cidrs.txt` and `cidrs-v6.txt` ->
  [cert-recon](../cert-recon/SKILL.md) (harvest certificate names from owned IP
  space) and host discovery (naabu/httpx, nmap/masscan `-iL`). An empty
  `cidrs.txt` means cert-recon's IP-space sweep has nothing to scan.
- Any new apexes cert-recon finds from these ranges go back through the
  apex-discovery merge before [subdomain-orchestrator](../subdomain-orchestrator/SKILL.md)
  runs per owned apex; [asm-report](../asm-report/SKILL.md) reads this folder.
