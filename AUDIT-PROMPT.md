# Audit prompt: what ran, what didn't, and why

Paste the block below into the **same Claude Code session** that is running (or has just run) the recon skills.
Paste it again any time: after each phase, after the whole run, and after every fix-up pass. It forces a
separate agent to go through every checklist step and every tool of all 12 skills (189 steps,
95 tool/key/input lines), ask whether each was done **for every domain**, and tell you what failed.

It is long on purpose: the full expected list is written out so nothing depends on the session's memory.
Set `<project>` on the first line if the session does not already know it.

This file is generated from the skills' own checklists. After editing any SKILL.md, regenerate it with
`python _shared/build_audit_prompt.py .` from the package root.

---

```text
RECON RUN AUDIT. Project folder: recon/<project>/ (use the project of the current run if not filled in).

Do this now, before any other recon work continues.

STEP 1 - SPAWN A SEPARATE AUDITOR
Start ONE new subagent (Agent/Task tool, fresh context) and give it everything from "AUDITOR BRIEF" down to
"END OF EXPECTED WORK" word for word, plus the absolute paths of SKILLS_ROOT and recon/<project>/. Do not
audit your own work yourself, do not shorten the brief or the list, and do not tell the auditor what you
think ran. If no subagent tool exists in this session, tell me so in one line, then perform the AUDITOR BRIEF
yourself strictly from the files on disk, not from memory of this conversation.

AUDITOR BRIEF
You are an independent auditor of a recon run. You did not do the work and you trust nothing you are told:
only files on disk and commands you run yourself count as evidence. You are read-only with one exception:
you write recon/<project>/AUDIT.md and recon/<project>/audit.json. You run no recon, install nothing, and
send no traffic to the target. You may run local version checks (e.g. `subfinder -version`).

A. The expected work is the EXPECTED WORK list below: every "[ ]" line, for all 12 skills. NOTHING in it is
   optional. If a skill's current SKILL.md under SKILLS_ROOT has a checklist step that is not in the list,
   add it; never remove one.

B. Build the domain list first, because every question is asked per domain:
   - SEEDS: the seed apex domain(s) the operator gave.
   - OWNED: every line of recon/<project>/apex/apexes-all-owned.txt (and each skill's own apexes-owned.txt).
   - CANDIDATES: every apex in the attribution files (acq, apex, revwhois, certs) with its verdict.
   - Also list: org names/aliases used, ASNs (owned + asns-for-review.tsv), CIDRs in asn/cidrs.txt, tenants.
   Write the counts at the top of the audit. An OWNED apex with no subs/<apex>/ folder is a finding.

C. Collect the evidence:
   1. recon/<project>/run-ledger.jsonl (one JSON object per line: ts, skill, target, step, tool, status,
      reason, install_attempt, outputs, count) and recon/<project>/RUN-LOG.md. When a step was logged more
      than once for the same target, the latest entry counts, but note earlier failures.
   2. The real output files under recon/<project>/ (acq, apex, asn, tenant, revwhois, certs, subs/<apex>,
      asm): existence, size, line/record count, modified time. Open them; do not trust names.
   3. Tooling on this machine: run the version/help check for every tool named in the list (mind $HTTPX_BIN
      and the Python-httpx name clash; look in recon/<project>/.tools/ and $(go env GOPATH)/bin too), and
      check which API-key env vars are set (report only set / not set, never a value).

D. Go through the EXPECTED WORK list line by line. For EVERY "[ ]" line, and for EVERY domain (or other
   target) that the skill's "APPLIES TO" line says it covers, answer the question "was this done for this
   domain?" with exactly one verdict:
   - RAN            ledger says done / done-after-install AND the output exists and agrees with it
   - RAN-EMPTY      ran and legitimately found nothing (count 0, with a ledger entry)
   - FAILED         ledger says failed; or says done but the output is missing, empty when it should not be,
                    truncated, or contradicted by the file (say which)
   - NOT PERFORMED  ledger says not-performed (quote the reason and the install attempt)
   - NO EVIDENCE    no ledger entry and no output: silently skipped. This is the worst verdict; say so.
   - NOT DUE YET    the run has not reached this phase (only when the whole phase has no entries)
   For a tool/key/input line the question is "was this tool actually run (or this key actually used) in
   every step that needs it, for every domain?"; a tool that is installed but has no ledger entry and no
   output is NO EVIDENCE.
   Never give one verdict for a whole skill: a step done for 9 of 10 apexes is 9 RAN and 1 finding, and the
   missing apex is named.
   Also flag: failed / not-performed entries with no reason; not-performed entries with no install attempt
   recorded; not-performed entries whose tool is in fact installed now, or whose env var is in fact set now
   (must be re-run); steps marked done before their inputs existed; loops that ended early without a logged
   reason (apex loop, pivot round 2, permutation rounds 2-3); OWNED apexes found late that never went
   through Phase 3 pivots or Phase 4; output files that no ledger entry claims.

E. Write recon/<project>/AUDIT.md:
   1. Headline: number of domains (seeds / owned / candidates), number of expected checks
      (steps x targets), counts per verdict, and one sentence: is the run complete or not.
   2. "FAILED / NOT PERFORMED / NO EVIDENCE" table, worst first: skill | domain or target | checklist step |
      tool or technique | verdict | reason (concrete: X and Y) | install attempted -> result | what data is
      missing from the results because of it | exact fix for the operator (install command, env var to set,
      input to supply).
   3. Per-skill checklist: the EXPECTED WORK list reproduced with each "[ ]" replaced by "[x]" only when it
      is RAN or RAN-EMPTY for EVERY domain it applies to; otherwise "[ ]" followed by "(done for N of M:
      missing <domains>)".
   4. Domain matrix: one row per OWNED apex, one column per skill, cell = steps done / steps expected.
   5. Tooling table: every tool, key and input in the list | installed / set now? | version | used in this
      run? | for how many domains.
   6. Re-run list: the exact skill + step + domain combinations to execute again, in funnel order.
   Write the same data to recon/<project>/audit.json:
   {"summary":{...},"domains":[...],"items":[{"skill","target","step","tool","verdict","reason",
   "install_attempt","missing_data","fix"}]}.
   Return to the main session: the headline, the full table from E.2, and the re-run list.

EXPECTED WORK (every line is mandatory; check each one against every domain it applies to)

### recon-acquisition-search   [PHASE 1]   (29 checklist steps)
APPLIES TO: once for the target company; candidate-level steps (16-23) for EVERY candidate apex.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+ (stdlib only) for scripts/asrank.py and scripts/ledger.py
  [ ] Web search and page fetch (the agent's own search/fetch tools)
  [ ] curl for direct HTTPS APIs (sec.gov, api.gleif.org, query.wikidata.org, crt.sh, rdap.org, web.archive.org)
  [ ] Go toolchain (installs the tools below)
  [ ] ProjectDiscovery dnsx
  [ ] ProjectDiscovery httpx ($HTTPX_BIN)
  [ ] ProjectDiscovery tlsx
  [ ] ProjectDiscovery uncover
  [ ] SHODAN_API_KEY env var (read by uncover)
  [ ] analyticsrelationships
  [ ] enumerepo
  [ ] GITHUB_TOKEN env var (passed to enumerepo)
  [ ] whois CLI (fallback for RDAP in step 22)
SCRIPTS IN THE SKILL FOLDER: scripts/asrank.py, scripts/ledger.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] recon-acquisition-search 1. Prerequisites and auto-install: check `python`, web search/fetch, `curl`, Go, `dnsx`, ProjectDiscovery `httpx` (`$HTTPX_BIN`), `tlsx`, `uncover`, `analyticsrelationships`, `enumerepo`, `whois`, and the env vars `SHODAN_API_KEY` and `GITHUB_TOKEN`; install whatever is missing; one ledger entry per tool and per key
  [ ] recon-acquisition-search 2. Set `<project>` (default: the target's slug), create `<outdir>` (default `recon/<project>/acq`) and `<outdir>/evidence/`; write `<outdir>/scope-notes.md` (the program's scope text, or the line "no scope text supplied")
  [ ] recon-acquisition-search 3. Resolve the target to its legal parent entity (ambiguous name: apply the conservative rule, log the alternatives); record ticker/CIK, LEI and Wikidata Q-ID
  [ ] recon-acquisition-search 4. Model-knowledge pass: write every acquisition/subsidiary/rebrand you already know, with domain and date, to `<outdir>/evidence/04-model-knowledge.json`
  [ ] recon-acquisition-search 5. SEC EDGAR: Exhibit 21 year-over-year diff, 8-K Item 2.01, S-4 / SC 13D/G / DEF 14A
  [ ] recon-acquisition-search 6. GLEIF: LEI record and `direct-children`
  [ ] recon-acquisition-search 7. Company registries: the parent's home-jurisdiction registry and OpenCorporates (previous names, group structure)
  [ ] recon-acquisition-search 8. Wikidata SPARQL (`P355`/`P199`/`P749` transitively, with `P856`)
  [ ] recon-acquisition-search 9. Wikipedia "List of mergers and acquisitions by <target>" and the infobox `subsidiaries` field (follow the citations)
  [ ] recon-acquisition-search 10. M&A databases: Crunchbase acquisitions list and Tracxn, plus the CB Insights / PitchBook public pages
  [ ] recon-acquisition-search 11. The target's own newsroom, investor-relations and "Our brands / Our companies" pages
  [ ] recon-acquisition-search 12. Press and web searches: every acquisition, tagline, divestiture, LinkedIn and trade-press query pattern
  [ ] recon-acquisition-search 13. CAIDA AS Rank pivot with `scripts/asrank.py` (save `<outdir>/asrank.json`); research every unfamiliar AS name; record all target ASNs
  [ ] recon-acquisition-search 14. Entity -> domain hop for every entity: Wikidata `P856`, acquisition press release, LinkedIn / Crunchbase / Wikipedia infobox, Wayback Machine; ccTLD homes, legacy domains, redirects; public-suffix aware; never invent a domain
  [ ] recon-acquisition-search 15. crt.sh organization search (`?O=<Full Legal Name>`) for every entity
  [ ] recon-acquisition-search 16. Build `candidates.txt` / `candidates-probe.txt` / `candidates-not-probed.txt`, then DNS probing with `dnsx` (A, CNAME, MX, NS)
  [ ] recon-acquisition-search 17. HTTP probing with ProjectDiscovery `httpx` (`$HTTPX_BIN`): status, title, redirect location, favicon hash, TLS grab
  [ ] recon-acquisition-search 18. TLS SAN / CN / subject-organization pivot with `tlsx`
  [ ] recon-acquisition-search 19. Favicon-hash pivot with `uncover` (Shodan, `SHODAN_API_KEY`)
  [ ] recon-acquisition-search 20. Analytics-ID pivot with `analyticsrelationships` (GA / GTM / AdSense IDs)
  [ ] recon-acquisition-search 21. GitHub org footprint with `enumerepo` (`GITHUB_TOKEN`)
  [ ] recon-acquisition-search 22. WHOIS / RDAP registrant lookup for every candidate apex; fill `pivots-registrant.txt`
  [ ] recon-acquisition-search 23. MX / NS comparison of every candidate against the parent apex
  [ ] recon-acquisition-search 24. Second round: run steps 14-23 again for the apexes the pivots added (two rounds maximum)
  [ ] recon-acquisition-search 25. Assign verdict OWNED / LIKELY / PARKED / UNRELATED to every apex (flag weak LIKELYs `low_confidence`)
  [ ] recon-acquisition-search 26. Timeline and divestiture check, then bucket each apex IN SCOPE / GRACE PERIOD / NEEDS CLARIFICATION / OUT OF SCOPE / UNVERIFIED
  [ ] recon-acquisition-search 27. Write `<outdir>/<target>-acquisitions.json`, `apexes-owned.txt` (OWNED only, sorted unique, ASCII, no BOM), `apexes-review.txt`, `divested.txt`, `pivots-registrant.txt`, `REPORT.md` (with the "Performed / Not performed" table)
  [ ] recon-acquisition-search 28. Print the JSON, the "Performed / Not performed" table and a 2-3 line summary naming the single highest-value next target; hand off to `apex-discovery` (step 2 of the funnel)
  [ ] recon-acquisition-search 29. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### apex-discovery   [PHASE 2]   (16 checklist steps)
APPLIES TO: once per project; probe / RDAP-WHOIS / DNS / attribution steps for EVERY candidate apex including the seeds; merge re-run after every pivot skill.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+ (stdlib only): ledger, scripts/probe_apexes.py, scripts/merge_apexes.py
  [ ] ProjectDiscovery httpx (Go binary): probe (status, title, TLS, IP, CDN, tech)
  [ ] Web search (Claude Code WebSearch / WebFetch tools): corroboration and the acquisition fallback
  [ ] RDAP client: curl (bash) / Invoke-WebRequest (PowerShell, built in)
  [ ] whois client: fallback for every candidate RDAP does not answer
  [ ] DNS client: dig (bash) / Resolve-DnsName (PowerShell, built in); nslookup is the fallback on every OS
SCRIPTS IN THE SKILL FOLDER: scripts/ledger.py, scripts/merge_apexes.py, scripts/probe_apexes.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] apex-discovery 1. Collect input and confirm authorization: seeds (apexes and/or company name), project name; create `<outdir>` = `recon/<project>/apex` unless the user gave an outdir; define the ledger helper
  [ ] apex-discovery 2. Prerequisites + auto-install, one ledger entry per tool: Python 3.8+, ProjectDiscovery httpx (`$HTTPX_BIN` if set, else `httpx`; `-version` must report projectdiscovery), web search tool, RDAP client (`curl` / `Invoke-WebRequest`), `whois`, DNS client (`dig` / `Resolve-DnsName` / `nslookup`); install whatever is missing, re-run its version check
  [ ] apex-discovery 3. Acquisition intake: read `recon/<project>/acq/apexes-owned.txt` and add its apexes as seeds; if the file is absent, log not-performed "acq output missing" and run the built-in fallback acquisition search (its own ledger entry)
  [ ] apex-discovery 4. Round 1 candidate generation, one ledger entry per class: sub-brands & products, ccTLD/gTLD variants, typo/defensive registrations, naming-convention siblings; rationale per candidate in `candidates-notes.md`
  [ ] apex-discovery 5. Round 1 web-search corroboration: search for every class and every candidate; record the source URL per candidate in `candidates-notes.md`
  [ ] apex-discovery 6. Round 2 candidate generation (the same four classes, seeded with every brand name and domain round 1 found), one ledger entry per class
  [ ] apex-discovery 7. Round 2 web-search corroboration of the round 2 candidates
  [ ] apex-discovery 8. Normalise candidates to registrable apexes (public-suffix aware), dedupe, keep the seeds as attribution baselines, write `candidates-raw.txt` (ASCII, no BOM)
  [ ] apex-discovery 9. Probe every candidate with httpx -> `candidates-httpx.json`; if httpx cannot run after the install attempt, log it and run the fallback `scripts/probe_apexes.py` -> `candidates-probe.jsonl`
  [ ] apex-discovery 10. RDAP lookup for EVERY candidate -> `rdap/<apex>.json` + `candidates-rdap-status.tsv`; `whois` for every candidate RDAP did not answer -> `rdap/<apex>.whois.txt`
  [ ] apex-discovery 11. NS, MX and SPF (TXT) lookup for EVERY candidate -> `candidates-dns.txt`
  [ ] apex-discovery 12. Attribute every candidate from the evidence as OWNED / LIKELY / PARKED / UNRELATED (no hit-count shortcuts)
  [ ] apex-discovery 13. Write `attribution.md` (apex | verdict | evidence | source URL), `apexes-owned.txt` (OWNED only) and `apexes-likely.txt` (LIKELY, for manual review)
  [ ] apex-discovery 14. Merge: run `scripts/merge_apexes.py recon/<project>` to union every `recon/<project>/*/apexes-owned.txt` into `apexes-all-owned.txt` (+ `apexes-all-owned-sources.tsv`)
  [ ] apex-discovery 15. Print the final report with the "Performed / Not performed" table; name the next skills (pivots, re-run of the merge, subdomain-orchestrator)
  [ ] apex-discovery 16. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### asn-recon   [PHASE 3]   (13 checklist steps)
APPLIES TO: once per project; for EVERY org name and alias, EVERY seed apex, and EVERY candidate ASN.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+
  [ ] asn_recon.py runs
  [ ] Go (builds asnmap)
  [ ] asnmap (ProjectDiscovery)
  [ ] PDCP_API_KEY (asnmap needs it)
  [ ] HTTPS to stat.ripe.net (RIPEstat, keyless)
  [ ] HTTPS to bgp.he.net, rdap.org, www.peeringdb.com, api.asrank.caida.org
  [ ] TCP/43 to whois.radb.net
  [ ] DNS resolution
  [ ] Web search tool (step 4)
SCRIPTS IN THE SKILL FOLDER: scripts/asn_recon.py, scripts/ledger.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] asn-recon 1. Prerequisites and auto-install: Python 3.8+, `scripts/asn_recon.py --help` runs, Go, `asnmap` (install it when missing), `PDCP_API_KEY` set, HTTPS to `stat.ripe.net` answers.
  [ ] asn-recon 2. Target and authorization: an organization name was given and the user stated the work is authorized (the only two stop conditions).
  [ ] asn-recon 3. Resolve the target: legal name, former names, acquired entities (from `recon/<project>/acq/*-acquisitions.json` when it exists), scope description, known ASNs, `<project>` -> `<outdir>/names.txt`.
  [ ] asn-recon 4. Suggest ASNs from model knowledge and from web search ("<name> ASN" for the name and every alias) -> `<outdir>/suggested-asns.txt`.
  [ ] asn-recon 5. Discover candidates (`auto`): bgp.he.net name search, RIPEstat searchcomplete, seed apexes from `recon/<project>/apex/apexes-all-owned.txt` (DNS -> RIPEstat network-info), known + suggested ASNs, asnmap (`-org`, `-d`) -> `<slug>-asn-candidates.json`.
  [ ] asn-recon 6. Corroborate every candidate (`auto`): RIPEstat as-overview holder, RDAP registrant, PeeringDB, CAIDA AS Rank, bgp.he.net AS page.
  [ ] asn-recon 7. Apply the ownership rule (`auto`): verdict OWNED / LIKELY / SHARED / UNRELATED per ASN; everything that is not OWNED -> `asns-for-review.tsv` with its reason.
  [ ] asn-recon 8. Build the OWNED ASNs (`auto`): RIPEstat announced prefixes -> `<slug>-asns.json`, `<slug>-targets.txt`, `cidrs.txt`, `cidrs-v6.txt`, `skipped-prefixes.tsv`.
  [ ] asn-recon 9. RADB fallback (`auto`): route objects from `whois.radb.net` for every ASN that returned no prefixes.
  [ ] asn-recon 10. Expand IPv4 (`auto`): flat address list `<slug>-ips.txt` when the collapsed IPv4 total is at most `--max-expand` (262144); above that it is logged not-performed.
  [ ] asn-recon 11. Review `skipped-prefixes.tsv` and `asns-for-review.tsv` -> `<outdir>/review-notes.md`; re-run `auto` once with a new `--alias` when the rule in step 11 allows it.
  [ ] asn-recon 12. Final report with the Performed / Not performed table; hand `cidrs.txt` / `cidrs-v6.txt` to cert-recon and host discovery.
  [ ] asn-recon 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user.

### recon-tenant-domains   [PHASE 3]   (18 checklist steps)
APPLIES TO: for EVERY seed domain, and again for one domain of EVERY other tenant that matches the org.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+ (stdlib only, no pip packages)
  [ ] HTTPS access to tenant.fyi (no account, no API key)
  [ ] Public Suffix List (data file)
  [ ] scripts/ledger.py (ships with the skill)
SCRIPTS IN THE SKILL FOLDER: scripts/ledger.py, scripts/tenant_domains.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] recon-tenant-domains 1. Confirm a target domain was given and it is in scope for an authorized engagement (the only two stop conditions; this skill does not check scope itself)
  [ ] recon-tenant-domains 2. Prerequisite check + auto-install: Python 3.8+ (`python3 --version` / `python --version` / `py -3 --version`); if missing, install it with the Auto-install command for the OS and re-check
  [ ] recon-tenant-domains 3. Pick `<project>` (default: the target's registrable apex) and run from the working directory that holds `recon/`
  [ ] recon-tenant-domains 4. Public Suffix List data file: bundled `scripts/.cache/public_suffix_list.dat` present, refreshed from publicsuffix.org when older than 30 days (the script does it; download it by hand if the file is gone)
  [ ] recon-tenant-domains 5. Normalize the input (URL / subdomain / wildcard -> bare domain), done by the script
  [ ] recon-tenant-domains 6. Tenant lookup for the seed domain on tenant.fyi (`/api/domains/<domain>`) to get its tenant ID; run with `--include-inactive`, never `--managed-only`
  [ ] recon-tenant-domains 7. Apex retry: the script retries with the seed's apex when the exact name is not in a tenant; when the seed is a subdomain that was found by its exact name, run the script again on the apex
  [ ] recon-tenant-domains 8. Pull every domain in that tenant (`/api/tenants/<tenant_id>`, paged, 500 per page), former domains included
  [ ] recon-tenant-domains 9. Classify each domain with the Public Suffix List (ICANN section): apex, subdomain, or Microsoft-issued `*.onmicrosoft.*`
  [ ] recon-tenant-domains 10. Fetch sign-in type (`Managed` / `Federated`) and STS host for every apex (`/api/domains?d=`, 50 per request)
  [ ] recon-tenant-domains 11. Confirm the three files exist in `recon/<project>/tenant/` (or `--out <outdir>`): `<domain>-tenant-domains.json`, `<domain>-apex.txt`, `apexes-owned.txt`
  [ ] recon-tenant-domains 12. MSP / shared-tenant sanity check: tenant name vs target org, size and thematic mix of the apex list
  [ ] recon-tenant-domains 13. Hand-off decision: single-org tenant -> `apexes-owned.txt` is handed off; mixed / MSP tenant -> re-run with `--shared-tenant` and log the hand-off as not-performed with the reason
  [ ] recon-tenant-domains 14. Record federated apexes and their STS hosts (ADFS / Okta / Ping) as recon leads
  [ ] recon-tenant-domains 15. Find the org's other tenants: `--search-tenants "<org name>" --project <project>`
  [ ] recon-tenant-domains 16. Re-run items 6-14 on one domain from each tenant whose name matches the org (fallback `--tenant-id <id>`), same `--project`; `apexes-owned.txt` accumulates
  [ ] recon-tenant-domains 17. Final report: the JSON, a 2-3 line summary, the "Performed / Not performed" table from the ledger, and the hand-off (apex-discovery merge, then `subdomain-orchestrator` per owned apex, then `asn-recon`)
  [ ] recon-tenant-domains 18. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### reverse-whois-recon   [PHASE 3]   (13 checklist steps)
APPLIES TO: for EVERY apex in apex/apexes-all-owned.txt (WHOIS, history, pivots) and EVERY kept pivot and EVERY candidate.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+ (stdlib only; runs the helper and the ledger)
  [ ] Local whois client (primary source for step 3)
  [ ] ProjectDiscovery httpx (step 9)
  [ ] Whoxy API key in env var WHOXY_API_KEY (steps 3 fallback, 4, 8; history and reverse lookups consume paid credits)
  [ ] WHOXY_MAX_QUERIES env var (cap on credit-spending reverse queries in step 8)
SCRIPTS IN THE SKILL FOLDER: scripts/ledger.py, scripts/whoxy_revwhois.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] reverse-whois-recon 1. Prerequisites + auto-install: Python 3, local `whois` client, ProjectDiscovery httpx (`$HTTPX_BIN` if set, else `httpx`); check `WHOXY_API_KEY` (unset -> every Whoxy step is logged not-performed "WHOXY_API_KEY not set", the user is told where to get a key, the run continues) and read `WHOXY_MAX_QUERIES` (default 50)
  [ ] reverse-whois-recon 2. Create `<outdir>` (default `recon/<project>/revwhois`, an explicit user outdir wins) and write the seed apexes to `seeds.txt` (the user's list, else `recon/<project>/apex/apexes-all-owned.txt`)
  [ ] reverse-whois-recon 3. Current WHOIS for each seed apex: local `whois` (primary) -> `<apex>-whois.txt`, plus the registrar-server re-query when the registrant block is missing; Whoxy `live` (fallback when local `whois` failed for that apex) -> `<apex>-whois.json`
  [ ] reverse-whois-recon 4. Historical WHOIS for each seed apex from Whoxy `history` -> `<apex>-history.json`
  [ ] reverse-whois-recon 5. Extract registrant/admin/tech/billing org, email and name pivots, dropping privacy-protected values, and add `recon/<project>/acq/pivots-registrant.txt` with `--extra` -> `pivots-companies.txt`, `pivots-emails.txt`, `pivots-names.txt`
  [ ] reverse-whois-recon 6. Prune noisy pivots by the stated rules (registrars, resellers, brand-protection firms, placeholder values, untied personal names) -> `pivots-pruned.txt` (what was removed and why)
  [ ] reverse-whois-recon 7. Dry-run the reverse queries: count credit-spending queries against `WHOXY_MAX_QUERIES` and tell the user the numbers (no pause, no approval)
  [ ] reverse-whois-recon 8. Reverse-WHOIS every kept pivot (company, email and name) via Whoxy, up to the cap -> `rev-*.json`, deduped `revwhois-candidates.txt`, `revwhois-candidates-pivots.tsv`, and `pivots-not-queried.txt` (pivots or pages left out, with the reason)
  [ ] reverse-whois-recon 9. Probe every candidate with ProjectDiscovery httpx -> `revwhois-httpx.json`
  [ ] reverse-whois-recon 10. Attribute each candidate OWNED / LIKELY / PARKED / UNRELATED with cited evidence -> `attribution.tsv` and `attribution.md`
  [ ] reverse-whois-recon 11. Run `owned` -> `apexes-owned.txt` (OWNED only, sorted unique, ASCII)
  [ ] reverse-whois-recon 12. Print the final report with the Performed / Not performed table taken from the ledger, and tell the user to re-run the apex-discovery merge
  [ ] reverse-whois-recon 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### cert-recon   [PHASE 3]   (13 checklist steps)
APPLIES TO: for EVERY owned apex and live host (tlsx) and EVERY confirmed-owned IPv4 CIDR (naabu, Caduceus); EVERY new apex candidate attributed.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3 (runs scripts/ledger.py)
  [ ] Node.js 18+ (runs scripts/caduceus-apexes.mjs, resolves the sanity-test IP)
  [ ] Go toolchain (installs tlsx, naabu, Caduceus)
  [ ] git (clones Caduceus for the source build)
  [ ] tlsx (ProjectDiscovery)
  [ ] naabu (ProjectDiscovery)
  [ ] Caduceus (g0ldencybersec)
  [ ] recon/<project>/asn/cidrs.txt (confirmed-owned IPv4 CIDRs from asn-recon)
SCRIPTS IN THE SKILL FOLDER: scripts/caduceus-apexes.mjs, scripts/ledger.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] cert-recon 1. Inputs: project name, known apexes (default `recon/<project>/apex/apexes-all-owned.txt`), live-host lists (`recon/<project>/subs/*/*-all-subdomains.txt` plus any file the user names), CIDR file `recon/<project>/asn/cidrs.txt`; stop only if no target is given or the target is not authorized
  [ ] cert-recon 2. Prerequisite check and auto-install: `python3`, `node`, `go`, `git`, `tlsx`, `naabu`, `caduceus` (version check -> install -> version check again); log each tool
  [ ] cert-recon 3. Setup: create `<outdir>/` (default `recon/<project>/certs`), write `<outdir>/apexes.txt` (known apexes) and `<outdir>/hosts.txt` (apexes + `www.` + live hosts), ASCII
  [ ] cert-recon 4. tlsx pass over `hosts.txt` on 443/8443 -> `<outdir>/names-from-hosts.txt`
  [ ] cert-recon 5. CIDR precondition: `recon/<project>/asn/cidrs.txt` exists and is non-empty -> IPv4 lines to `<outdir>/sweep-cidrs.txt`; if missing or empty log steps 5, 7, 8 not-performed "no confirmed-owned CIDRs"
  [ ] cert-recon 6. Caduceus sanity test (tlsx proof + 3 Caduceus runs on one known HTTPS IP); if it shows the empty-output bug, build from source with the documented fix and repeat the test
  [ ] cert-recon 7. naabu pre-filter of `sweep-cidrs.txt` on 443/8443 -> `<outdir>/live-ips.txt`, `<outdir>/live-ips.cidr`; on failure log it and feed the CIDRs straight to Caduceus
  [ ] cert-recon 8. Caduceus sweep of the IPv4 CIDRs (JSONL, wildcards on) -> `<outdir>/caduceus.jsonl`, then the non-empty / truncation check
  [ ] cert-recon 9. Run `<skill-dir>/scripts/caduceus-apexes.mjs` over both outputs -> `cert-hostnames.txt`, `new-apex-candidates.txt`, `apex-evidence.tsv`, `internal-name-candidates.txt`
  [ ] cert-recon 10. Attribute every new apex candidate (OWNED / LIKELY / PARKED / UNRELATED) -> `attribution.md`, `apexes-owned.txt` (OWNED only, ASCII, no BOM)
  [ ] cert-recon 11. Review internal-looking names -> `internal-names.txt`
  [ ] cert-recon 12. Print the final report with the Performed / Not performed table; hand off `cert-hostnames.txt` (subdomain merge) and `apexes-owned.txt` (re-run the apex-discovery merge)
  [ ] cert-recon 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### subdomain-orchestrator   [PHASE 4]   (12 checklist steps)
APPLIES TO: once for EVERY apex in apex/apexes-all-owned.txt (one subs/<apex>/ folder each).
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Phase skills subdomain-passive, subdomain-brute, subdomain-permutations, subdomain-prober
  [ ] Python 3.8+
  [ ] Go (to install the tools below)
  [ ] subfinder (subdomain-passive)
  [ ] dnsx (subdomain-brute, subdomain-permutations)
  [ ] httpx (ProjectDiscovery, not the Python httpx package) (subdomain-prober)
  [ ] DNS wordlist
  [ ] Public resolvers
  [ ] API keys in env vars GITHUB_TOKEN, GITLAB_TOKEN, PDCP_API_KEY (plus keys in subfinder's provider-config.yaml)
SCRIPTS IN THE SKILL FOLDER: scripts/ledger.py, scripts/ledger_report.py, scripts/merge_subs.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] subdomain-orchestrator 1. Confirm target and scope: `<project>`, the apex list (default `recon/<project>/apex/apexes-all-owned.txt`, or the one `<apex>` given by the user), the wordlist path if the user gave one, and `<outdir>` (default `recon/<project>/subs/<apex>`, absolute path). An apex whose scope is not confirmed is logged not-performed and the run moves to the next apex
  [ ] subdomain-orchestrator 2. Prerequisite check and auto-install: the four phase skills, Python 3, Go, subfinder, dnsx, ProjectDiscovery httpx (`$HTTPX_BIN` or `httpx`), and the key env vars `GITHUB_TOKEN`, `GITLAB_TOKEN`, `PDCP_API_KEY` (see Prerequisites); one ledger entry each
  [ ] subdomain-orchestrator 3. Phase 1, passive: run subdomain-passive (every engine in its checklist), which writes `<outdir>/<apex>-passive-all.txt`
  [ ] subdomain-orchestrator 4. Phase 2a, brute force: run subdomain-brute with the given wordlist, or with no wordlist so that it downloads the SecLists DNS wordlist itself; it writes `<outdir>/<apex>-brute.txt`
  [ ] subdomain-orchestrator 5. Phase 2b, permutation seed: `merge_subs.py --inputs` the passive and brute files into `<outdir>/<apex>-perm-seed.txt`
  [ ] subdomain-orchestrator 6. Phase 2c, permutations: when the seed is non-empty, run subdomain-permutations on it; it writes `<outdir>/<apex>-permutations.txt`. Seed empty: log not-performed, reason "passive+brute set is empty"
  [ ] subdomain-orchestrator 7. Phase 3, merge: `merge_subs.py --inputs` the passive, brute and permutations files plus `recon/<project>/certs/cert-hostnames.txt` into `<outdir>/<apex>-all-subdomains.txt`; one ledger entry for the merge and one for the cert-hostnames input
  [ ] subdomain-orchestrator 8. Phase 4, probe: when the merge is non-empty, run subdomain-prober on the merged file with the httpx flags `-cname -tls-grab`; it writes `<outdir>/<apex>-live.json`, `<outdir>/<apex>-live.txt` and its triage lists. Merge empty: log not-performed, reason "merge found 0 hosts"
  [ ] subdomain-orchestrator 9. CNAME/TLS evidence check: confirm `<apex>-live.json` carries `cname` and `tls` fields; if not, re-run the probe once with the flags and log the result
  [ ] subdomain-orchestrator 10. Final report: build the Performed / Not performed table from the ledger with `ledger_report.py`, write `<outdir>/<apex>-enum-report.txt` (format below) and show it to the user
  [ ] subdomain-orchestrator 11. Repeat items 1-10 for the next apex; after the last one give the per-apex summary and hand `recon/<project>/` to asm-report
  [ ] subdomain-orchestrator 12. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### subdomain-passive   [PHASE 4a]   (13 checklist steps)
APPLIES TO: for EVERY apex in apex/apexes-all-owned.txt; EVERY engine on every apex.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+ (crt.sh, merge, ledger)
  [ ] Go (to install the engines)
  [ ] subfinder (engine 1)
  [ ] subfinder provider keys
  [ ] github-subdomains
  [ ] GITHUB_TOKEN
  [ ] gitlab-subdomains
  [ ] GITLAB_TOKEN
  [ ] chaos
  [ ] PDCP_API_KEY
  [ ] assetfinder
  [ ] amass
  [ ] Network access to crt.sh, GitHub, GitLab, data providers
SCRIPTS IN THE SKILL FOLDER: scripts/check_tools.py, scripts/crtsh.py, scripts/ledger.py, scripts/merge_passive.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] subdomain-passive 1. Confirm the target apex domain is given and in scope
  [ ] subdomain-passive 2. Prerequisites + auto-install: run `python scripts/check_tools.py`; auto-install every `[MISSING TOOL]` (Go first when it is missing), re-run the check; note every `[KEY NOT SET]`
  [ ] subdomain-passive 3. Create `<outdir>` (default `recon/<project>/subs/<target>`, or the directory subdomain-orchestrator or the user passes)
  [ ] subdomain-passive 4. Run subfinder, engine 1, all sources (`subfinder -d <target> -all -silent`) -> `<outdir>/<target>-subfinder.txt`
  [ ] subdomain-passive 5. Query crt.sh with `python scripts/crtsh.py` -> `<target>-crt.txt`
  [ ] subdomain-passive 6. Run github-subdomains (needs `GITHUB_TOKEN`, read from the environment, no `-t`) -> `<target>-github.txt`
  [ ] subdomain-passive 7. Run gitlab-subdomains (needs `GITLAB_TOKEN`, read from the environment, no `-t`) -> `<target>-gitlab.txt`
  [ ] subdomain-passive 8. Run chaos (needs `PDCP_API_KEY`) -> `<target>-chaos.txt`
  [ ] subdomain-passive 9. Run assetfinder -> `<target>-assetfinder.txt`
  [ ] subdomain-passive 10. Run amass passive -> `<target>-amass.txt`
  [ ] subdomain-passive 11. Merge and normalise with `python scripts/merge_passive.py <target> <outdir>` -> `<target>-passive-all.txt` plus per-engine unique counts
  [ ] subdomain-passive 12. Print the final report (per-engine counts, Performed / Not performed table, merged total, output path)
  [ ] subdomain-passive 13. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### subdomain-brute   [PHASE 4b]   (12 checklist steps)
APPLIES TO: for EVERY apex in apex/apexes-all-owned.txt.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3 (ledger, downloads, counts, wildcard filter)
  [ ] dnsx (ProjectDiscovery)
  [ ] Go (install route for dnsx only)
  [ ] Subdomain wordlist
  [ ] DNS resolver list
SCRIPTS IN THE SKILL FOLDER: scripts/get_dnsx.py, scripts/ledger.py, scripts/wildcard_filter.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] subdomain-brute 1. Collect inputs: `<target>` apex domain (authorised / in scope), `<project>`, `<outdir>` (default `recon/<project>/subs/<target>`; an outdir passed by the user or subdomain-orchestrator wins) and `<wordlist>` path when one was given. Never ask for a wordlist.
  [ ] subdomain-brute 2. Prerequisite check and auto-install: Python 3 (`python --version` / `python3 --version`) and dnsx (`dnsx -version`); install whatever is missing (dnsx: `go install`, then release binary via `scripts/get_dnsx.py`, then install Go and retry), re-run the version check
  [ ] subdomain-brute 3. Create `<outdir>`
  [ ] subdomain-brute 4. Wordlist: use the given `<wordlist>`; when none was given (or the given file does not exist) download SecLists `Discovery/DNS/subdomains-top1million-20000.txt` to `<outdir>/wordlist.txt`
  [ ] subdomain-brute 5. Resolvers: download trickest `resolvers.txt` to `<outdir>/resolvers.txt`; fallback 1 trickest `resolvers-trusted.txt`; fallback 2 the public resolvers `1.1.1.1` / `8.8.8.8` / `9.9.9.9` (each attempt logged)
  [ ] subdomain-brute 6. Count wordlist entries and resolvers
  [ ] subdomain-brute 7. Wildcard check: resolve three random non-existent labels under `<target>` with dnsx, save `<outdir>/wildcard-check.txt`
  [ ] subdomain-brute 8. dnsx brute force (`-d <target> -w <wordlist> -a -resp`) writing `<outdir>/<target>-brute-raw.txt`; fallback list mode (`-l <outdir>/brute-targets.txt`) when the primary form fails
  [ ] subdomain-brute 9. Wildcard filtering: (a) `scripts/wildcard_filter.py` removes hosts that only return the wildcard IPs and writes `<outdir>/<target>-brute.txt`; (b) dnsx `-wd <target>` pass over the result when the zone has wildcard DNS
  [ ] subdomain-brute 10. Count resolved subdomains and sanity-check the result (empty output, count close to the wordlist size)
  [ ] subdomain-brute 11. Print the final report with the Performed / Not performed table and hand `<target>-brute.txt` to the next recon step
  [ ] subdomain-brute 12. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### subdomain-permutations   [PHASE 4c]   (14 checklist steps)
APPLIES TO: for EVERY apex in apex/apexes-all-owned.txt; EVERY generator and EVERY round.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+
  [ ] Go toolchain
  [ ] dnsx (primary resolver)
  [ ] httpx (ProjectDiscovery)
  [ ] alterx
  [ ] dnsgen
  [ ] subfinder (needed when only a domain was given)
  [ ] Resolver list
SCRIPTS IN THE SKILL FOLDER: scripts/ledger.py, scripts/subperm.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] subdomain-permutations 1. Target and scope: a target (list or domain) is given and the user is authorised to test it. Fix `<apex>`, `<project>` and `<outdir>` (`recon/<project>/subs/<apex>`).
  [ ] subdomain-permutations 2. Prerequisites and auto-install: check Python 3.8+, Go, `dnsx`, ProjectDiscovery `httpx`, `alterx`, `dnsgen` (and `subfinder` when only a domain was given). Install whatever is missing, re-check, export `DNSX_BIN` / `HTTPX_BIN`.
  [ ] subdomain-permutations 3. Resolver list: download the trusted resolver list to `<outdir>/resolvers.txt`.
  [ ] subdomain-permutations 4. Known list: a file, a pasted list saved to `<outdir>/known.txt`, or (only a domain given) a passive `subfinder` run into `<outdir>/known.txt`.
  [ ] subdomain-permutations 5. Pattern analysis: `subperm.py --analyze-only` (writes `analysis.json` and the normalised `known-clean.txt`).
  [ ] subdomain-permutations 6. alterx pass, default patterns: `<outdir>/alterx.txt`.
  [ ] subdomain-permutations 7. alterx pass, target pattern file (`patterns.txt`): `<outdir>/alterx-patterns.txt`.
  [ ] subdomain-permutations 8. dnsgen pass: `<outdir>/dnsgen.txt` (PowerShell writes it with `-Encoding ascii`).
  [ ] subdomain-permutations 9. Main run of `scripts/subperm.py`: built-in generator with `--aggressive`, merge of the alterx and dnsgen candidates (`--candidates`), wildcard filtering, resolution with dnsx (primary) or the built-in resolver (fallback), pipeline file names (`<apex>-permutations.txt`).
  [ ] subdomain-permutations 10. HTTP probe of every new host with ProjectDiscovery httpx (`--http`, same command; `$HTTPX_BIN` honoured): `http.json`.
  [ ] subdomain-permutations 11. Read `report.md` and `summary.json`: patterns, hits per strategy and per generator, wildcard zones, dangling-CNAME leads, candidates cut by the caps.
  [ ] subdomain-permutations 12. Rounds 2 and 3: feed the new hosts back in and repeat items 5-11 in `<outdir>/round2`, `<outdir>/round3`; append what they find to `<apex>-permutations.txt`. A round is not run only when the round before it added 0 hosts.
  [ ] subdomain-permutations 13. Hand off: findings summary, the Performed / Not performed table, and (orchestrator mode) the completion block and the `<target>-*.txt` files.
  [ ] subdomain-permutations 14. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user.

### subdomain-prober   [PHASE 4d]   (9 checklist steps)
APPLIES TO: for EVERY apex in apex/apexes-all-owned.txt; EVERY merged host probed.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+ (stdlib only; runs scripts/parse_httpx.py and scripts/ledger.py)
  [ ] ProjectDiscovery httpx (Go binary)
  [ ] Go toolchain (used to build httpx)
  [ ] PDCP_API_KEY environment variable (ProjectDiscovery cloud key, used by -asn)
  [ ] curl and unzip (release-binary route on bash)
SCRIPTS IN THE SKILL FOLDER: scripts/ledger.py, scripts/parse_httpx.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] subdomain-prober 1. Confirm inputs and scope: `<target>` (the apex), the subdomain list `<subs>` (one host per line) and `<outdir>` (default `recon/<project>/subs/<apex>`; an explicit outdir wins); confirm the hosts are in scope for the program and remove any host whose scope is not confirmed (log each removal)
  [ ] subdomain-prober 2. Prerequisites + auto-install: Python 3 works (else install it); resolve the httpx binary (`$HTTPX_BIN` if set, else `httpx`) and confirm it is ProjectDiscovery's, not the Python `httpx` client; when it is missing or the wrong one, install it (`go install`, else the release binary into `recon/<project>/.tools/`, else install Go and `go install`), set `HTTPX_BIN` for the run and re-check
  [ ] subdomain-prober 3. Build the probe input: trim, de-duplicate and write `<outdir>/<target>-probe-input.txt` without a BOM; count the hosts
  [ ] subdomain-prober 4. ASN enrichment (`-asn`): check `PDCP_API_KEY`; when it is set, `-asn` is part of the step 5 run; when it is not set, log "asn enrichment" as not-performed, tell the user how to get the key, and run step 5 without `-asn`
  [ ] subdomain-prober 5. Probe with httpx across ports 80,443,8080,8443,4443,8888 with `-cname` (CNAME records) and `-tls-grab` (TLS certificate data), plus IP, web server, title, technology detection, redirect location, status code and content length, to JSON lines at `<outdir>/<target>-live.json` (re-run with `-resume` when a run was interrupted)
  [ ] subdomain-prober 6. Triage with `scripts/parse_httpx.py`: write the live / live-clean / 200 / redirects / auth-required / interesting lists and print the summary report (inline bash/PowerShell fallback when Python cannot be installed)
  [ ] subdomain-prober 7. Review, three passes written to `<outdir>/<target>-probe-review.md`: (a) `<target>-interesting.txt` (admin/staging/dev/login/API titles or hostnames, non-default ports, debug indicators), (b) CNAMEs pointing at third-party services, (c) TLS certificates that are expired, self-signed or issued for other names
  [ ] subdomain-prober 8. Hand off: report the summary, the review notes and the output file paths to the user or the calling skill (subdomain-orchestrator; asm-report reads `<target>-live.json` later)
  [ ] subdomain-prober 9. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

### asm-report   [PHASE 5]   (27 checklist steps)
APPLIES TO: once per project, covering EVERY owned apex and EVERY live host.
TOOLS, KEYS AND INPUTS THAT MUST HAVE BEEN USED OR ATTEMPTED:
  [ ] Python 3.8+ (stdlib only): all scripts/*.py, the ledger
  [ ] PowerShell 5.1+ / 7: fallback form of the collector and the PDF step when the Python form fails
  [ ] Go (Mode B; builds the three tools below)
  [ ] subfinder (Mode B, step 5)
  [ ] dnsx (Mode B, step 7)
  [ ] ProjectDiscovery httpx (Mode B, step 8)
  [ ] curl (Mode B, step 14)
  [ ] Chrome, Chromium, Edge or Brave (step 24)
  [ ] subfinder provider API keys (Mode B, step 4)
SCRIPTS IN THE SKILL FOLDER: scripts/asm-collect.ps1, scripts/asm_collect.py, scripts/asm_stats.py, scripts/html-to-pdf.ps1, scripts/html_to_pdf.py, scripts/ledger.py, scripts/pd_install.py, scripts/rebake_template.py, scripts/run_coverage.py
CHECKLIST STEPS (was each one done, for every target above? was each tool in it run?):
  [ ] asm-report 1. Scope, target and mode: confirm authorization, the apex domain(s), `<project>` and `<outdir>` (default `recon/<project>/asm`); mode is decided by a file check: Mode A when `recon/<project>/subs/*/<apex>-live.json` exists, otherwise Mode B.
  [ ] asm-report 2. Prerequisites and auto-install: Python 3, a Chromium-based browser (Chrome, Chromium, Edge or Brave); in Mode B also Go, `subfinder`, `dnsx`, ProjectDiscovery httpx (`$HTTPX_BIN` if set, else `httpx`; not the Python `httpx`) and `curl`. Install whatever is missing, re-run its version check.
  [ ] asm-report 3. Evidence inventory under `recon/<project>/`: `subs/<apex>/<apex>-live.json`, `<apex>-all-subdomains.txt`, the prober triage lists and enum report, `apex/apexes-all-owned.txt` + `apex/attribution.md`, `acq/`, `revwhois/`, `certs/`, `asn/`, `tenant/`, `screens/`, `findings/*.finding.json`, `SUMMARY.md`; one ledger entry per input.
  [ ] asm-report 4. Mode B collect - subfinder provider API keys check (`provider-config.yaml`), per apex.
  [ ] asm-report 5. Mode B collect - `subfinder -all` passive enumeration, per apex -> `<outdir>/<apex>/subs.txt`.
  [ ] asm-report 6. Mode B collect - crt.sh certificate-transparency query (3 attempts), per apex -> merged into `subs.txt`.
  [ ] asm-report 7. Mode B collect - `dnsx` resolution with explicit resolvers, per apex -> `<outdir>/<apex>/resolved.txt`.
  [ ] asm-report 8. Mode B collect - httpx probe (status, title, tech, IP, CNAME, web server, TLS grab, redirects), per apex -> `<outdir>/<apex>/httpx.jsonl`. Steps 4-8 are one run of `scripts/asm_collect.py` (fallback `scripts/asm-collect.ps1`) per apex; `collect-status.json` gives the ledger entries.
  [ ] asm-report 9. Stats: `scripts/asm_stats.py` over every httpx/subs file -> `<outdir>/asm-stats.json` (apexes, subdomains, unique live hosts, IPs, technologies, status distribution, TLS-flagged hosts).
  [ ] asm-report 10. Reconcile the computed numbers against `SUMMARY.md` and every `<apex>-enum-report.txt`; record each discrepancy.
  [ ] asm-report 11. Discovery funnel and per-host status distribution.
  [ ] asm-report 12. Surface category for every live host (prod / non-prod / auth / api / internal / parked).
  [ ] asm-report 13. Exposure themes, all 8, each judged and logged on its own: 13.1 subdomain-takeover candidates, 13.2 non-production exposure, 13.3 authentication / admin portals, 13.4 sensitive / internal-looking surface, 13.5 legacy / EOL technology, 13.6 technology and version disclosure, 13.7 TLS / certificate issues, 13.8 surface sprawl.
  [ ] asm-report 14. TLS confirmation with `curl -kvI` for every TLS-flagged host (Mode B) -> `<outdir>/tls-confirm/<host>.txt`.
  [ ] asm-report 15. Finding sidecars: map every `findings/*.finding.json` to an observation card.
  [ ] asm-report 16. Asset inventory: one row per unique live host, none left out.
  [ ] asm-report 17. Third-party / vendor footprint table plus the technology and infrastructure picture.
  [ ] asm-report 18. Attribution notes: why each apex / asset group is in scope (acq, revwhois, certs, asn, tenant, `apex/attribution.md`); LIKELY apexes listed as unconfirmed.
  [ ] asm-report 19. Recommendations P1-P4, each tied to its observation(s).
  [ ] asm-report 20. "Where to look first" shortlist (3-7 hosts or groups) for the next testing phase.
  [ ] asm-report 21. Run coverage: `scripts/run_coverage.py` over `recon/<project>/run-ledger.jsonl` (and `AUDIT.md` / `audit.json` when present) -> `<outdir>/run-coverage.html`, `.md`, `.json`.
  [ ] asm-report 22. Build HTML: fill every `{{PLACEHOLDER}}` of `assets/asm-template.html` with components from `references/asm-components.html`, append `run-coverage.html` to the methodology value; write `<outdir>/asm-<target>-<date>.html` as UTF-8.
  [ ] asm-report 23. Quality checks, all 9: 23.1 no leftover placeholders or logo tokens, 23.2 no "armada", 23.3 eyebrow / logos / footer, 23.4 live-host count == table rows == `live_hosts_unique`, 23.5 every observation card complete and free of CVSS / exploitation, 23.6 mode rule (A: no traffic to the target; B: failed sources named), 23.7 offline-openable (no external fetches), 23.8 Run Coverage section present and matches the ledger, 23.9 PDF exists and is non-trivial in size (run after step 24).
  [ ] asm-report 24. PDF: `scripts/html_to_pdf.py` (fallback `scripts/html-to-pdf.ps1` on Windows) -> `<outdir>/asm-<target>-<date>.pdf`; no browser found -> install one, retry.
  [ ] asm-report 25. Run coverage refresh: re-run `scripts/run_coverage.py --update-html`; when it reports `changed`, render the PDF again.
  [ ] asm-report 26. Final report in chat: file paths, headline numbers, top observations, and the "Performed / Not performed" table from `<outdir>/run-coverage.md`.
  [ ] asm-report 27. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user.

END OF EXPECTED WORK

STEP 2 - TELL THE OPERATOR
When the auditor returns, show me in chat, without softening or trimming:
- the headline (domains, checks, counts per verdict);
- every FAILED, NOT PERFORMED and NO EVIDENCE item as:
  <skill> / step <N> / <tool or technique> / <domain>: could not be performed because <reason>;
  install tried: <command -> result>; missing from results: <what>; fix: <what I must do>;
- for each skill, "done for N of M domains" for any step that is not complete everywhere;
- the path to recon/<project>/AUDIT.md.
If there are none, say "Audit clean: every checklist step of every skill ran for every domain."

STEP 3 - REMEDIATE, THEN CARRY ON (do not stop the workflow)
For every item on the re-run list, in funnel order: open that skill's SKILL.md and perform the step for that
domain. If its tool is missing, try to install it with the skill's Auto-install commands, then retry. If it
still cannot be done, write the ledger entry (status not-performed, with the reason and the install
attempt), tell me in one line "NOT PERFORMED: <skill> / <step> / <tool> / <domain>: <reason>", and move on
to the next item. Never wait for me, and never abandon the rest of the run because one item failed.
NO EVIDENCE items must always be executed now; they are never acceptable in the final state.
When a re-run produces new apexes or hosts, feed them forward as the skills say (re-run the apex-discovery
merge, run the Phase 3 pivots and subdomain-orchestrator for new apexes, probe new hosts).

STEP 4 - RE-AUDIT
After remediation, repeat STEP 1 with a NEW auditor subagent and the same full list. Stop when the audit is
clean, or after 3 audit rounds, or when the only items left are NOT PERFORMED for a reason that an install
or re-run cannot fix here (API key not set, paid credits, service down, scope not confirmed). Then give me
the final list of what could not be performed, for which domains, and why, and resume the main workflow
where it was (or, if the recon phases are finished, run asm-report so its Run Coverage section reflects the
final audit).
```

---

## Notes

- **When to paste it:** after Phase 3 (apex pivots), after Phase 4 (subdomains), and before the report.
  `STARTER-PROMPT.md` tells the session to run this audit at those points by itself; pasting it by hand
  forces one at any moment.
- **Why a separate agent:** the session that did the work tends to report what it meant to do. The auditor
  starts with no memory of the run and only believes the ledger, the output files and the tools it can see.
- **Files it produces:** `recon/<project>/AUDIT.md` (readable) and `recon/<project>/audit.json` (for scripts;
  asm-report reads it for its Run Coverage section). Each round overwrites them; `run-ledger.jsonl` and
  `RUN-LOG.md` keep the full history.
- **What a "NOT PERFORMED" usually needs from you:** install a tool the agent could not install (no admin
  rights, no Go), set an API key (`WHOXY_API_KEY`, `GITHUB_TOKEN`, `GITLAB_TOKEN`, `PDCP_API_KEY`,
  `SHODAN_API_KEY`, subfinder provider keys), or raise `WHOXY_MAX_QUERIES`. Fix it, then paste this again.
