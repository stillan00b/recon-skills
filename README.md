# Recon Skills Package

Twelve Claude Code skills for bug-bounty / attack-surface recon: find the apex (root) domains and IP space an
organization owns, enumerate and probe their subdomains, and write an ASM report. They run on Linux, macOS and
Windows (bash or PowerShell). Only use them against targets you are authorized to test.

Tool, runtime and API-key requirements: see [PREREQUISITES.md](PREREQUISITES.md).
To run everything end to end (with the loops and the final report), paste the prompt in
[STARTER-PROMPT.md](STARTER-PROMPT.md). To check a run, paste [AUDIT-PROMPT.md](AUDIT-PROMPT.md) into the same
session: a separate agent audits what ran and what didn't, and why.

**Nothing in these skills is optional.** Every checklist step, tool and technique is performed on every run.
If a tool is missing the agent tries to install it; if that fails, or an API key is not set, the step is
recorded as not performed with the reason in `recon/<project>/run-ledger.jsonl` and `RUN-LOG.md` (written by
each skill's `scripts/ledger.py`), the user is told, and the run continues.

## The skills, in funnel order

| # | Skill | Purpose | Main outputs (in `recon/<project>/...`) |
|---|---|---|---|
| 1 | `recon-acquisition-search` | **Run first.** Builds the corporate family (acquisitions, mergers, subsidiaries bought, rebrands, divestitures) and the domain each entity used on its own. | `acq/`: `<target>-acquisitions.json`, `apexes-owned.txt`, `REPORT.md` |
| 2 | `apex-discovery` | Brand/ccTLD/gTLD variants and naming-convention siblings, checked with registrar/WHOIS/DNS/HTTP evidence. **Consolidation hub:** merges every `*/apexes-owned.txt` into one list. | `apex/`: `attribution.md`, `apexes-owned.txt`, `apexes-all-owned.txt` |
| 3 | `reverse-whois-recon` | Pivots on WHOIS registrant org/email/name and reverse-queries Whoxy for other domains with the same identity. | `revwhois/`: `pivots-*.txt`, `attribution.md`, `apexes-owned.txt` |
| 3 | `cert-recon` | Pulls names from TLS certificates: tlsx over hosts, Caduceus sweep over owned IPv4 CIDRs; extracts new apexes. | `certs/`: `cert-hostnames.txt`, `attribution.md`, `apexes-owned.txt`, `internal-names.txt` |
| 3 | `asn-recon` | Finds the ASNs the org really owns and turns them into scan-ready CIDR lists. | `asn/`: `<slug>-asns.json`, `cidrs.txt`, `cidrs-v6.txt` |
| 3 | `recon-tenant-domains` | Lists the other apex domains in the same Microsoft 365 / Entra ID tenant (via tenant.fyi). | `tenant/`: `<domain>-tenant-domains.json`, `apexes-owned.txt` |
| 4 | `subdomain-orchestrator` | Runs once per owned apex: drives the four subdomain-* skills below, merges, probes, reports. | `subs/<apex>/`: `<apex>-all-subdomains.txt`, `<apex>-live.txt`, `<apex>-enum-report.txt` |
| 4a | `subdomain-passive` | Passive collection (subfinder, crt.sh, GitHub/GitLab, chaos, assetfinder, amass). | `subs/<apex>/<apex>-passive-all.txt` |
| 4b | `subdomain-brute` | DNS brute force with dnsx, a wordlist and fresh resolvers, with wildcard check. | `subs/<apex>/<apex>-brute.txt` |
| 4c | `subdomain-permutations` | Learns naming conventions from known hosts, generates and resolves permutations. | `subs/<apex>/<apex>-permutations.txt` |
| 4d | `subdomain-prober` | Probes hosts with ProjectDiscovery httpx on common web ports; triage lists. | `subs/<apex>/<apex>-live.json`, `<apex>-live.txt`, `<apex>-interesting.txt` |
| 5 | `asm-report` | Builds a self-contained HTML + PDF attack-surface report from `recon/<project>/` (or after its own passive sweep when no evidence exists), with a Run coverage section listing what was not performed. | `asm/`: `asm-<target>-<date>.html` (+ `.pdf`), `asm-stats.json` |

Typical flow: 1 -> 2 -> the step-3 pivots (run asn-recon before cert-recon if you want the IP sweep) -> re-run the
apex-discovery merge -> 4 for each apex in `apex/apexes-all-owned.txt` -> 5. Every skill also runs standalone.

## Output layout

Everything goes under `recon/<project>/` (default `<project>` = the target's slug, e.g. company name or root
domain), one subfolder per skill. A user-supplied output directory always wins.

```
recon/<project>/
  acq/        recon-acquisition-search   apexes-owned.txt + <target>-acquisitions.json ...
  apex/       apex-discovery             apexes-owned.txt + apexes-all-owned.txt (merged) ...
  revwhois/   reverse-whois-recon        apexes-owned.txt ...
  certs/      cert-recon                 apexes-owned.txt, cert-hostnames.txt ...
  asn/        asn-recon                  cidrs.txt (IPv4), cidrs-v6.txt (IPv6) ...
  tenant/     recon-tenant-domains       apexes-owned.txt ...
  subs/<apex>/  subdomain-orchestrator and the subdomain-* skills
  asm/        asm-report
```

Hand-off contract:

- Every apex-producing skill writes `apexes-owned.txt` in its own subfolder: one registrable apex per line, verdict
  **OWNED** only, sorted, unique, ASCII, no BOM. Richer files (JSON, `attribution.md`) sit next to it.
- Apex verdicts everywhere are **OWNED / LIKELY / PARKED / UNRELATED**.
- `apex-discovery` merges all `recon/<project>/*/apexes-owned.txt` into `recon/<project>/apex/apexes-all-owned.txt`,
  which is the input list for subdomain-orchestrator.
- `asn-recon` writes `cidrs.txt` / `cidrs-v6.txt`; cert-recon reads `cidrs.txt` for its IP sweep.

## Install

Copy the **12 skill folders** (and `AUDIT-PROMPT.md`, so sessions can find it) into one of:

- Linux/macOS: `~/.claude/skills/`
- Windows: `%USERPROFILE%\.claude\skills\`
- or a project's `.claude/skills/`

Keep the folder names exactly as shipped (lowercase) and keep hidden dot-folders (e.g.
`recon-tenant-domains/scripts/.cache/`). Install all 12 together: subdomain-orchestrator calls the subdomain-*
skills, and the apex skills hand files to each other.

`_shared/` holds the master copy of `ledger.py` (already copied into every skill's `scripts/`) and the generator for `AUDIT-PROMPT.md`; it is for maintaining the package, not for installing.

**Do not ship `_archive/`.** It holds the author's pre-cleanup originals under old names; installing it would load
duplicate, conflicting skills.

Then work through [PREREQUISITES.md](PREREQUISITES.md) (at minimum Python 3.8+, Node.js 18+, and ProjectDiscovery
httpx, dnsx and subfinder). If another `httpx` (the Python package) shadows ProjectDiscovery's, set `HTTPX_BIN` to
the ProjectDiscovery binary; every skill honours it.

## Authorized use only

External recon touches third-party infrastructure. Use these skills **only**
against targets you own or are explicitly authorized in writing to assess
(a signed engagement or an in-scope bug-bounty program). Stay within scope and
applicable law.

## License

[MIT](LICENSE)
