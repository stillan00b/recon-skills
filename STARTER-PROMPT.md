# Starter prompt: full recon run

Paste the block below into Claude Code (in an empty working folder) after installing the 12 skill folders and
working through PREREQUISITES.md. Fill in the lines under **TARGET** first. Everything else can stay as is.

---

```text
Run a full, authorized recon engagement with my installed recon skills, in funnel order, looping until the
attack surface is exhausted, then build the ASM report.

TARGET
- Company / program: <Company Name>
- Seed apex domain(s): <example.com, example.net>
- Scope rules (paste program scope, wildcards, exclusions): <paste or "all assets owned by the company">
- Wordlist: <path to a DNS wordlist, or leave blank to auto-download SecLists top-20000>
- Whoxy query cap (WHOXY_MAX_QUERIES): <50>

SKILL MAP
The skills are folders under SKILLS_ROOT. Find SKILLS_ROOT first: check ./.claude/skills/, then
~/.claude/skills/ (Windows: %USERPROFILE%\.claude\skills\), and confirm all 12 folders below exist. Before
running a skill, read its SKILL.md in full and perform EVERY numbered item of its "## Checklist" and obey its
"## Execution rules (mandatory)". Every skill folder also has scripts/ledger.py (the run ledger helper, same
file in each). Run scripts by full path
(SKILLS_ROOT/<folder>/scripts/<file>), from the working folder that holds ./recon/.

SKILLS_ROOT/
|-- recon-acquisition-search/      PHASE 1: companies the target acquired + the domains they used
|   |-- SKILL.md                   checklist, search method, verdict rules, JSON output format
|   |-- references/sources.md      where to look for M&A evidence (SEC, Wikipedia, Crunchbase, press)
|   `-- scripts/asrank.py          CAIDA AS Rank org lookup -> ASNs tied to absorbed companies
|       OUT: recon/<project>/acq/  <target>-acquisitions.json, apexes-owned.txt, REPORT.md
|
|-- apex-discovery/                PHASE 2: brand/TLD variants + the CONSOLIDATION HUB
|   |-- SKILL.md                   checklist, candidate generation, probing, attribution
|   `-- scripts/
|       |-- probe_apexes.py        stdlib HTTP/TLS probe; fallback when ProjectDiscovery httpx is missing
|       `-- merge_apexes.py        unions recon/<project>/*/apexes-owned.txt -> apex/apexes-all-owned.txt
|       OUT: recon/<project>/apex/ attribution.md, apexes-owned.txt, apexes-likely.txt,
|                                  apexes-all-owned.txt (+ apexes-all-owned-sources.tsv)  <- MASTER LIST
|
|-- asn-recon/                     PHASE 3 pivot: ASNs the org really owns -> CIDR lists
|   |-- SKILL.md                   checklist, ownership rule (no human confirm), review file
|   `-- scripts/asn_recon.py       `auto` = discover + corroborate + build (RIPEstat, bgp.he.net, RDAP, PeeringDB, AS Rank, RADB)
|       OUT: recon/<project>/asn/  <slug>-asn-candidates.json, <slug>-asns.json, <slug>-targets.txt,
|                                  cidrs.txt (IPv4), cidrs-v6.txt, skipped-prefixes.tsv, asns-for-review.tsv
|
|-- recon-tenant-domains/          PHASE 3 pivot: other apexes in the same Microsoft 365 / Entra tenant
|   |-- SKILL.md                   checklist, MSP/shared-tenant sanity check
|   `-- scripts/
|       |-- tenant_domains.py      tenant.fyi lookup, PSL apex classification, sign-in type
|       `-- .cache/public_suffix_list.dat   bundled Public Suffix List (offline fallback)
|       OUT: recon/<project>/tenant/ <domain>-tenant-domains.json, <domain>-apex.txt, apexes-owned.txt
|
|-- reverse-whois-recon/           PHASE 3 pivot: same registrant org/email/name -> more domains (Whoxy, PAID)
|   |-- SKILL.md                   checklist, pivot pruning, credit dry-run, attribution
|   `-- scripts/whoxy_revwhois.py  subcommands for live/history/reverse lookups, pivots, `owned`
|       OUT: recon/<project>/revwhois/ pivots-*.txt, revwhois-candidates.txt, attribution.md, apexes-owned.txt
|
|-- cert-recon/                    PHASE 3 pivot: names from TLS certs (tlsx on hosts, Caduceus on CIDRs)
|   |-- SKILL.md                   checklist, Caduceus build/sanity test, attribution
|   `-- scripts/caduceus-apexes.mjs  Node: extracts hostnames/new apexes from Caduceus + tlsx output
|       IN:  apex/apexes-all-owned.txt, asn/cidrs.txt
|       OUT: recon/<project>/certs/ cert-hostnames.txt, new-apex-candidates.txt, attribution.md,
|                                   apexes-owned.txt, internal-names.txt
|
|-- subdomain-orchestrator/        PHASE 4: runs once per OWNED apex, drives the four skills below
|   |-- SKILL.md                   checklist, phase order, report format
|   `-- scripts/
|       |-- merge_subs.py          merges phase files (or --inputs ...), keeps in-scope hosts only
|       `-- ledger_report.py       prints the Performed / Not performed table for one apex from the ledger
|       OUT: recon/<project>/subs/<apex>/ <apex>-all-subdomains.txt, <apex>-live.txt, <apex>-enum-report.txt
|
|-- subdomain-passive/             PHASE 4a: subfinder (MANDATORY), crt.sh, GitHub/GitLab, chaos, assetfinder, amass
|   |-- SKILL.md
|   `-- scripts/
|       |-- check_tools.py         which engines + API-key env vars are available (never prints values)
|       |-- crtsh.py               crt.sh certificate-transparency pull
|       `-- merge_passive.py       merges per-engine files, reports each engine's unique hits
|       OUT: subs/<apex>/<apex>-passive-all.txt
|
|-- subdomain-brute/               PHASE 4b: dnsx brute force + fresh resolvers + wildcard check
|   |-- SKILL.md
|   `-- scripts/
|       |-- get_dnsx.py            downloads the dnsx release binary when go install is not possible
|       `-- wildcard_filter.py     drops wildcard-only hits from dnsx output
|       OUT: subs/<apex>/<apex>-brute.txt, <apex>-brute-raw.txt, resolvers.txt, wordlist.txt
|
|-- subdomain-permutations/        PHASE 4c: learn naming patterns, generate + resolve permutations
|   |-- SKILL.md
|   `-- scripts/subperm.py         stdlib generator + resolver (also drives dnsx/alterx/httpx)
|       OUT: subs/<apex>/<apex>-permutations.txt
|
|-- subdomain-prober/              PHASE 4d: ProjectDiscovery httpx on web ports (use -cname -tls-grab)
|   |-- SKILL.md
|   `-- scripts/parse_httpx.py     splits httpx JSONL into triage lists
|       OUT: subs/<apex>/<apex>-live.json, <apex>-live.txt, <apex>-live-clean.txt,
|            <apex>-interesting.txt, <apex>-auth-required.txt
|
`-- asm-report/                    PHASE 5: self-contained HTML + PDF attack-surface report
    |-- SKILL.md                   checklist, Mode A (existing evidence) vs Mode B (collect), 8-theme analysis
    |-- assets/asm-template.html   report template with logos embedded (fill {{PLACEHOLDERS}})
    |-- assets/asm-skeleton.html   editable template source; *.png logos
    |-- references/asm-components.html     HTML components to paste into the template
    `-- scripts/
        |-- asm_stats.py           dedupes httpx rows, computes the numbers -> asm/asm-stats.json
        |-- asm_collect.py         Mode B passive collection (asm-collect.ps1 = Windows twin)
        |-- html_to_pdf.py         headless Chromium print-to-PDF (html-to-pdf.ps1 = Windows twin)
        |-- pd_install.py          installs subfinder / dnsx / httpx (go install, else release binary)
        |-- run_coverage.py        builds the report's Run Coverage section from the ledger + audit.json
        `-- rebake_template.py     rebuilds the template from the skeleton (only if the skeleton is edited)
        OUT: recon/<project>/asm/ asm-<target>-<date>.html (+ .pdf), asm-stats.json

GROUND RULES
- I am authorized to test this target. Still: never scan or probe anything that is not OWNED and in scope.
  Only confirmed-owned CIDRs (asn/cidrs.txt) are swept. Apexes marked LIKELY and ASNs in
  asn/asns-for-review.tsv are listed for my review and logged, never scanned.
- <project> = slug of the company name. All output goes under ./recon/<project>/ using the OUT paths above.
  Do not invent other paths or file names.
- NOTHING IS OPTIONAL. Every checklist item, tool, engine, data source and technique of every skill is
  performed for every target it applies to. Do not skip a step because it looks slow, redundant or low-value.
- Missing or broken tool: try to install it yourself with the skill's Auto-install commands (go install,
  release binary, pipx/pip --user, winget/brew/apt with sudo -n), re-check, then run the step. Do not ask first.
- If it still cannot be done (install failed, API key not set, service down, no input): DO NOT STOP. Write
  the ledger entry (status not-performed or failed, with the reason and the install attempt), tell me in one
  line "NOT PERFORMED: <skill> / <step> / <tool>: <reason>; install tried: <cmd> -> <result>", and continue
  with the next step. One failure never ends a skill, a phase or the run.
- Ledger: after every checklist step AND every individual tool/engine/source inside a step, run
  SKILLS_ROOT/<skill>/scripts/ledger.py --project-dir recon/<project> --skill <skill> --target <target>
  --step "<N> <name>" --tool <tool> --status done|done-after-install|failed|not-performed [--reason ...]
  [--install ...] [--outputs ...] [--count N]. It writes recon/<project>/run-ledger.jsonl and RUN-LOG.md.
  A tool that ran and found nothing is "done" with --count 0.
- Never wait for me. Where a decision is needed use the skill's written conservative rule (asn-recon: only
  ASNs whose holder matches the org, the rest go to asns-for-review.tsv; reverse-whois-recon: spend Whoxy
  credits up to the cap above, the rest go to pivots-not-queried.txt) and log what was left out.
- AUDIT CHECKPOINTS: after Phase 3 (and its loop), after Phase 4 (and its loops), and before Phase 5, run
  the audit procedure in AUDIT-PROMPT.md (look in the working folder, then SKILLS_ROOT, then its parent).
  If the file cannot be found, do this instead: spawn a SEPARATE subagent with fresh context that reads every
  skill's numbered checklist, recon/<project>/run-ledger.jsonl and the real output files, gives every
  checklist step and tool per target a verdict (RAN / RAN-EMPTY / FAILED / NOT PERFORMED / NO EVIDENCE),
  and writes recon/<project>/AUDIT.md. Either way: show me every FAILED / NOT PERFORMED / NO EVIDENCE item
  with its reason, re-run those items (install first if needed), re-audit with a new subagent (max 3
  rounds), then carry on.

PHASE 1 - CORPORATE FAMILY
1. recon-acquisition-search/ on <Company Name> -> acq/apexes-owned.txt.

PHASE 2 - APEX DISCOVERY + CONSOLIDATION
2. apex-discovery/ with the seed apexes plus acq/apexes-owned.txt -> apex/. Then run
   apex-discovery/scripts/merge_apexes.py recon/<project> -> apex/apexes-all-owned.txt.

PHASE 3 - PIVOTS (seeded from apex/apexes-all-owned.txt)
3. asn-recon/ (company + acquired entity names, seeds = apexes-all-owned.txt): scripts/asn_recon.py auto
   (applies the ownership rule itself) -> asn/cidrs.txt, cidrs-v6.txt; everything not confirmed owned
   -> asn/asns-for-review.tsv.
4. recon-tenant-domains/ (scripts/tenant_domains.py) on the primary seed apex, and on one domain from each
   other confirmed tenant -> tenant/apexes-owned.txt. Do not hand off a mixed/MSP tenant.
5. reverse-whois-recon/ (scripts/whoxy_revwhois.py) over apexes-all-owned.txt -> revwhois/apexes-owned.txt
   (spends Whoxy credits up to the cap; no key = logged NOT PERFORMED, continue).
6. cert-recon/ with apexes-all-owned.txt and asn/cidrs.txt; post-process with scripts/caduceus-apexes.mjs
   -> certs/apexes-owned.txt, cert-hostnames.txt.
   Steps 3-5 are independent: run them in parallel subagents if available, then 6 (it needs 3's cidrs.txt).
7. Re-run apex-discovery/scripts/merge_apexes.py. Diff apexes-all-owned.txt against the previous version.

APEX LOOP (repeat until dry)
8. If step 7 added new OWNED apexes, run Phase 3 again for ONLY the new apexes (reverse-whois-recon on their
   registrant pivots, cert-recon on them, recon-tenant-domains if one looks like a different tenant,
   asn-recon only if a new organization name appeared), then merge again.
   Stop when a full pass adds zero new OWNED apexes, or after 3 passes (tell me if it was still growing).
   Put all LIKELY apexes (apex/apexes-likely.txt and the other attribution files) in a review list for me;
   do not enumerate them unless I promote them.

PHASE 4 - SUBDOMAINS (once per OWNED apex in apex/apexes-all-owned.txt)
9. subdomain-orchestrator/ for each apex -> subs/<apex>/: subdomain-passive/ (subfinder is mandatory, plus
   every other engine) -> subdomain-brute/ + subdomain-permutations/ -> subdomain-orchestrator/scripts/merge_subs.py ->
   subdomain-prober/ with -cname -tls-grab. One apex at a time, or several in subagents if available;
   each apex stays in its own subs/<apex>/ folder.
10. Fold in certificate names: for each apex, re-run merge_subs.py with
    --target <apex> --outdir recon/<project>/subs/<apex> --inputs <apex>-passive-all.txt <apex>-brute.txt
    <apex>-permutations.txt recon/<project>/certs/cert-hostnames.txt   (only files that exist; it keeps
    in-scope hosts only). Probe only hosts not already in <apex>-live.txt with subdomain-prober/ and append.

SUBDOMAIN LOOP (repeat until dry)
11. For any apex whose set grew in step 10, run subdomain-permutations/scripts/subperm.py again seeded with
    the full <apex>-all-subdomains.txt, re-merge, and probe only the new hosts. Stop for that apex when a
    pass finds no new resolving hosts, or after 3 passes.
12. If Phase 4 revealed a new registrable apex the target owns (CNAMEs, cert SANs, redirects), attribute it,
    add it to apex/apexes-owned.txt with evidence, re-run the merge, and run the APEX LOOP and Phase 4 for
    that apex only.

PHASE 5 - REPORT
13. asm-report/ in Mode A (existing evidence) over recon/<project>/: scripts/asm_stats.py for the numbers,
    fill assets/asm-template.html using references/asm-components.html, then scripts/html_to_pdf.py
    (PDF is mandatory; install a Chromium browser if none is found) -> asm/. Its "Run coverage" section must
    list everything in the ledger / AUDIT.md that failed or was not performed. Run all its quality checks.

FINISH
14. Give me: the report path(s); counts per phase (apexes by source, ASNs/CIDRs, subdomains, live hosts);
    how many passes each loop took and why it stopped; the LIKELY-apex and "verify ownership" review lists;
    the final audit result with every item that could not be performed and why (from recon/<project>/AUDIT.md);
    and the top items from the report's "where to look first".
```

---

## Notes

- **Resuming:** if the session runs out or breaks, start a new one in the same folder, paste the prompt again,
  and add "Resume from recon/<project>/RUN-LOG.md". Every skill writes to fixed paths, so finished steps are
  skipped.
- **Audit on demand:** paste [AUDIT-PROMPT.md](AUDIT-PROMPT.md) into the same session at any time to force
  a separate agent to check what ran, what didn't and why. The prompt above already runs it at three points.
- **Nothing is optional:** every skill tries to install missing tools itself and logs anything it could not
  do to `recon/<project>/run-ledger.jsonl` and `RUN-LOG.md` without stopping.
- **Cost points:** reverse-whois-recon spends Whoxy credits. The Caduceus IP sweep and DNS brute force are
  the slowest steps.
- **Loop limits:** the 3-pass caps in steps 8 and 11 are defaults; raise them for large targets.
