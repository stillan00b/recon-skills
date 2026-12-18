# Prerequisites: Recon Skills Package

This file lists everything the 12 skills in this package need. It was checked against the
`SKILL.md` files and scripts in the 12 skill folders (`_archive/` is not part of the package).
See [README.md](README.md) for what each skill does and where it writes its output.

**Skills (funnel order):** recon-acquisition-search, apex-discovery, reverse-whois-recon, cert-recon,
asn-recon, recon-tenant-domains, subdomain-orchestrator, subdomain-passive, subdomain-brute,
subdomain-permutations, subdomain-prober, asm-report.

## Read this first: nothing is optional any more

Every skill now performs **every** step, tool and data source on every run. The "Required? / Optional"
columns below only tell you how much is lost when an item is missing; they no longer mean a step may be left
out. For each missing tool the agent **tries to install it itself** (go install, release binary into
`recon/<project>/.tools/`, pipx / pip --user, winget / brew / `sudo -n apt-get`). If that fails, or an API key
is not set, the step is written to `recon/<project>/run-ledger.jsonl` and `RUN-LOG.md` as *not performed* with
the reason, the operator is told in chat, and the run continues.

So the more of this list is installed and the more keys are set **before** the run, the fewer
"NOT PERFORMED" lines the audit ([AUDIT-PROMPT.md](AUDIT-PROMPT.md)) will report. For full coverage install
everything in sections 1-2 and set every key in section 4. Tools that used to be mentions only and are now
run: **alterx**, **dnsgen**, **asnmap**, **naabu**, **amass**, **uncover**, **enumerepo**,
**AnalyticsRelationships**, **whois**, **dig/nslookup**, and a Chromium browser for the PDF.

Environment variables added: `WHOXY_MAX_QUERIES` (cap on paid reverse-WHOIS queries, default 50) and
`ASM_ANALYST` (report footer credit).

## TL;DR: minimum setup

| You want to... | Install |
|---|---|
| Run all the skills at a basic level | Python 3.8+, Node.js 18+ and ProjectDiscovery **httpx**, **dnsx** and **subfinder** |
| Get full coverage | Also install the latest stable Go (to build the tools), git, **tlsx**, **Caduceus**, a Chromium-based browser, and the API keys listed in section 4 |

- **No pip or npm packages are required.** Every bundled script uses only the Python or Node standard library.
- **Only one paid key exists:** `WHOXY_API_KEY`, for reverse-whois-recon.
- Every other key is free; each unset key means one or more sources are logged as not performed.

> **Warning: httpx name clash.** The Python package `httpx` (e.g. `pip install httpx[cli]`, or pulled in as a
> dependency) puts its own `httpx` command on PATH, and it often shadows the ProjectDiscovery tool. Run
> `httpx -version`: it must print a ProjectDiscovery banner or `Current Version: v1.x`. Two fixes, either works:
> - **PATH order:** put the Go bin folder (`$(go env GOPATH)/bin`, Windows `%USERPROFILE%\go\bin`) *before*
>   Python's Scripts/bin folder on PATH.
> - **`HTTPX_BIN`:** set it to the full path of the ProjectDiscovery binary. Every skill that runs httpx honours it
>   (bash: `"${HTTPX_BIN:-httpx}"`; PowerShell: `$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }; & $httpx ...`).

---

## 1. Runtimes

| Name | Used by | Required? | What you lose without it | Linux | macOS | Windows | Verify |
|---|---|---|---|---|---|---|---|
| **Python 3.8+** (stdlib only) | recon-acquisition-search (`asrank.py`), asn-recon (`asn_recon.py`), recon-tenant-domains (`tenant_domains.py`), reverse-whois-recon (`whoxy_revwhois.py`), subdomain-permutations (`subperm.py`), subdomain-passive (`check_tools.py`, `crtsh.py`, `merge_passive.py`), subdomain-orchestrator (`merge_subs.py`), subdomain-prober (`parse_httpx.py`), apex-discovery (`probe_apexes.py`), asm-report (`asm_collect.py`, `asm_stats.py`, `html_to_pdf.py`, `rebake_template.py`), subdomain-brute (download one-liners) | **Required** for most skills | Most skills stop without it. For subdomain-prober and apex-discovery, Python is a fallback only: without it you get no triage lists and no fallback probe. subdomain-brute can use `curl` and `wc -l` instead. | `sudo apt install python3` / `sudo dnf install python3` | **Recommended:** `brew install python`. If you use the python.org installer instead, run its `Install Certificates.command` (in `/Applications/Python 3.x/`) once, or every HTTPS script fails with `CERTIFICATE_VERIFY_FAILED`. | `winget install Python.Python.3.12` or the python.org installer. **Avoid the Microsoft Store stub:** if `python` opens the Store or prints nothing, turn off the `python.exe` / `python3.exe` entries under Settings > Apps > Advanced app settings > App execution aliases, or just use `py -3`. | `python3 --version` (Windows: `py -3 --version` or `python --version`) |
| **Node.js 18+** | cert-recon (`scripts/caduceus-apexes.mjs`) | **Required** for cert-recon | The cert-recon post-processing step cannot run. | Distro package only if it is version 18 or later (`sudo apt install nodejs`); otherwise use nvm or the nodejs.org binaries | `brew install node` | `winget install OpenJS.NodeJS.LTS` | `node --version` |
| **Go (latest stable)** | Installing tools with `go install` (all ProjectDiscovery tools, Caduceus, github-subdomains, gitlab-subdomains, assetfinder, enumerepo) | Optional | Nothing, if you use the prebuilt release binaries instead. **Caduceus has to be built from source if you need the bug fix described in section 2.** | Tarball from https://go.dev/dl (distro `golang-go` is often too old) | `brew install go` | `winget install GoLang.Go` | `go version`. Then put `$(go env GOPATH)/bin` on PATH (Windows: `%USERPROFILE%\go\bin`), ahead of Python's Scripts folder (see the httpx warning). |
| **git** | Cloning Caduceus to patch and build it from source (cert-recon) | Optional | You cannot apply the Caduceus fix; use an unaffected release binary or skip the IP sweep. | `sudo apt install git` / `sudo dnf install git` | `xcode-select --install` or `brew install git` | `winget install Git.Git` | `git --version` |
| **PowerShell 5.1 / 7** | asm-report (`asm-collect.ps1`, `html-to-pdf.ps1`) | Optional | Nothing. The Python versions of these scripts do the same jobs on every OS. | See the PowerShell install docs on learn.microsoft.com | `brew install --cask powershell` | Built in (5.1); 7: `winget install Microsoft.PowerShell` | `$PSVersionTable.PSVersion` |

---

## 2. CLI tools

All ProjectDiscovery (PD) tools install the same way on Linux, macOS and Windows: with `go install` as shown,
or from a prebuilt binary on the project's GitHub Releases page.

| Tool | Used by | Required? | What you lose without it | Install (all OSes unless noted) | Verify |
|---|---|---|---|---|---|
| **httpx** (ProjectDiscovery) | subdomain-prober, subdomain-orchestrator (phase 4), asm-report (Collect mode), apex-discovery, reverse-whois-recon (step 6), subdomain-permutations (`--http`), recon-acquisition-search | **Required** for subdomain-prober, subdomain-orchestrator and asm-report Collect mode. Optional elsewhere. | subdomain-prober stops. apex-discovery falls back to `probe_apexes.py`. reverse-whois-recon attributes from WHOIS evidence only. | `go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest` | `httpx -version` (must show ProjectDiscovery). Override the binary with `HTTPX_BIN`. |
| **dnsx** (ProjectDiscovery) | subdomain-brute, asm-report (Collect mode), subdomain-permutations, subdomain-orchestrator, recon-acquisition-search | **Required** for subdomain-brute and asm-report Collect mode. Optional elsewhere. | subdomain-brute stops. subdomain-permutations uses its slower built-in UDP resolver. | `go install -v github.com/projectdiscovery/dnsx/cmd/dnsx@latest` | `dnsx -version`. The path can be overridden with `DNSX_BIN`. |
| **subfinder** (ProjectDiscovery) | subdomain-passive, asm-report (Collect mode), subdomain-orchestrator, subdomain-permutations | **Required** for asm-report Collect mode. Strongly recommended for subdomain-passive. | subdomain-passive loses its biggest source and keeps going with crt.sh and the other engines. asm-report Collect mode stops. | `go install -v github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest` | `subfinder -version` |
| **tlsx** (ProjectDiscovery) | cert-recon (step 3: SAN/CN grab from hostnames), recon-acquisition-search (optional ownership pivot) | Recommended for cert-recon; optional elsewhere | cert-recon skips step 3 (no certificate names from apexes/live hosts); the Caduceus IP sweep still runs. | `go install github.com/projectdiscovery/tlsx/cmd/tlsx@latest` | `tlsx -version` |
| **Caduceus** (g0ldencybersec) | cert-recon (cert sweep of IPv4 CIDRs) | Optional | Step 5 is skipped: no certificate discovery across IP space. | `go install github.com/g0ldencybersec/Caduceus/cmd/caduceus@latest` or a release binary. **v1.0.5 drops output.** To fix it, `git clone` the repo, patch it as described under "Known Caduceus bug" in cert-recon/SKILL.md, and `go install` from the checkout. | `caduceus -h` |
| **naabu** (ProjectDiscovery) | cert-recon (pre-filters ports 443/8443) | Optional | CIDRs go straight to Caduceus, which is slower on large ranges. | `go install -v github.com/projectdiscovery/naabu/v2/cmd/naabu@latest`. This needs libpcap: on Linux `sudo apt install libpcap-dev`. On Windows use the release binary plus Npcap. | `naabu -version` |
| **alterx** (ProjectDiscovery) | subdomain-permutations | Optional | No extra permutation patterns; the built-in generator is used. | `go install -v github.com/projectdiscovery/alterx/cmd/alterx@latest` | `alterx -version` |
| **chaos** (chaos-client) | subdomain-passive | Optional; needs `PDCP_API_KEY` | No Chaos dataset. | `go install -v github.com/projectdiscovery/chaos-client/cmd/chaos@latest` | `chaos -version` |
| **uncover** (ProjectDiscovery) | recon-acquisition-search (favicon-hash pivot) | Optional; needs `SHODAN_API_KEY` | No favicon pivot. You can search the hash in the Shodan web UI instead. | `go install github.com/projectdiscovery/uncover/cmd/uncover@latest` | `uncover -version` |
| **asnmap** (ProjectDiscovery) | asn-recon (extra ASN source, run every time) | Optional; needs `PDCP_API_KEY` | Nothing. | `go install github.com/projectdiscovery/asnmap/cmd/asnmap@latest` | `asnmap -version` |
| **github-subdomains** (gwen001) | subdomain-passive | Optional; needs `GITHUB_TOKEN` | No subdomains from GitHub code search. | `go install github.com/gwen001/github-subdomains@latest` | `github-subdomains -h` |
| **gitlab-subdomains** (gwen001) | subdomain-passive | Optional; needs `GITLAB_TOKEN` | No subdomains from GitLab. | `go install github.com/gwen001/gitlab-subdomains@latest` | `gitlab-subdomains -h` |
| **assetfinder** (tomnomnom) | subdomain-passive | Optional | One less passive engine. | `go install github.com/tomnomnom/assetfinder@latest` | `assetfinder -h` |
| **amass** (OWASP) | subdomain-passive (`amass enum -passive`) | Optional (the slowest engine) | One less passive engine. | macOS: `brew install amass`. Linux and Windows: release binary from github.com/owasp-amass/amass; see the project README. | `amass -version` |
| **enumerepo** (trickest) | recon-acquisition-search (GitHub org footprint) | Optional; needs `GITHUB_TOKEN` | No GitHub org pivot. | `go install github.com/trickest/enumerepo@latest` | `enumerepo -h` |
| **AnalyticsRelationships** (Josue87) | recon-acquisition-search (shared GA/GTM ID pivot) | Optional | No analytics-ID pivot. | See the project README at github.com/Josue87/AnalyticsRelationships | `analyticsrelationships -h` |
| **whois** client | reverse-whois-recon, asn-recon (manual cross-check), recon-acquisition-search | Optional | reverse-whois-recon uses Whoxy `--live` instead, which costs credits. Otherwise use the RDAP web pages (`https://rdap.org/domain/<apex>`, `https://rdap.org/autnum/<asn-number>`). | Linux: `sudo apt install whois` / `sudo dnf install whois`. macOS: built in. Windows: Sysinternals Whois (download from learn.microsoft.com/sysinternals) or WSL. | `whois --version` (Linux); on any OS, `whois <apex>` |
| **curl** | asm-report (manual TLS check in Mode B), subdomain-brute (fallback downloader) | Optional | You confirm TLS findings from httpx data only. | Preinstalled on macOS, Windows 10+ and most Linux; otherwise `sudo apt install curl` | `curl --version`. In Windows PowerShell 5.1 use `curl.exe --version`, because plain `curl` is an alias for Invoke-WebRequest. |
| OpenSSH client + a remote host | apex-discovery, subdomain-passive (optional: run httpx or amass on a VPS) | Optional | Nothing. Everything can run locally. | Built into Linux, macOS and Windows 10+ | `ssh -V` |

Tools that are named but **not needed**:
- `nmap` and `masscan` are only suggested as consumers of the asn-recon target files.
- `puredns`, `massdns`, `gotator` and `ripgen` are only mentioned as alternatives.
- `ffuf` and `nuclei` are explicitly excluded by asm-report.

---

## 3. Python / Node packages

| Package | Used by | Required? | Install | Verify |
|---|---|---|---|---|
| *(none required)* | Every bundled `.py` and `.mjs` script uses only the standard library | - | - | - |
| **dnsgen** | subdomain-permutations (optional alternative generator) | Optional | `pipx install dnsgen` or `pip install dnsgen` (all OSes) | `dnsgen --help` |

**Do not** `pip install httpx[cli]` on a recon box, because of the name clash described at the top. If something
else already installed it, fix PATH order or set `HTTPX_BIN`.

---

## 4. API keys and accounts

Set each key as an environment variable (the skills read them from the environment; never pass a key on the command line):
- bash/zsh: `export NAME='value'`
- PowerShell: `$env:NAME = 'value'`

| Env var / location | Service | Used by | Required? | What you lose without it | How to get it | Verify (does not print the value) |
|---|---|---|---|---|---|---|
| `WHOXY_API_KEY` | Whoxy (paid credits) | reverse-whois-recon | **Required** for its history, reverse and live steps (3-5) | Only local `whois` pivot extraction runs. | Create an account at whoxy.com and buy credits. | bash: `test -n "$WHOXY_API_KEY" && echo set`; PowerShell: `if ($env:WHOXY_API_KEY) { 'set' }` |
| `GITHUB_TOKEN` | GitHub PAT (no scopes needed) | subdomain-passive (github-subdomains), recon-acquisition-search (enumerepo), subdomain-orchestrator | Optional | GitHub sources are skipped. | github.com/settings/tokens | `python3 subdomain-passive/scripts/check_tools.py` (shows set / not set) |
| `GITLAB_TOKEN` | GitLab PAT with `read_api` | subdomain-passive (gitlab-subdomains), subdomain-orchestrator | Optional | The GitLab source is skipped. | GitLab, User settings > Access Tokens | `check_tools.py` as above |
| `PDCP_API_KEY` (older chaos builds use `CHAOS_KEY`) | ProjectDiscovery Cloud (free) | subdomain-passive (chaos), subdomain-prober (httpx `-asn`), asn-recon (asnmap, optional) | Optional | No Chaos data. In subdomain-prober, drop `-asn`. | cloud.projectdiscovery.io (or `httpx -auth` / `asnmap -auth`) | `check_tools.py` as above |
| `SHODAN_API_KEY` | Shodan | recon-acquisition-search (uncover favicon pivot) | Optional | No favicon pivot. | shodan.io account | bash: `test -n "$SHODAN_API_KEY" && echo set` |
| subfinder `provider-config.yaml` | Shodan, Censys, SecurityTrails, VirusTotal, etc. | subdomain-passive, asm-report, subdomain-orchestrator | Optional | subfinder runs with free sources only, so coverage is lower. | Edit `~/.config/subfinder/provider-config.yaml` (Windows: `%USERPROFILE%\.config\subfinder\provider-config.yaml`) | `subfinder -ls` |

Keyless public services the skills query need outbound HTTPS only:

| Service | Used by |
|---|---|
| stat.ripe.net (RIPEstat) | **asn-recon (required)** |
| bgp.he.net | asn-recon |
| whois.radb.net (TCP/43) | asn-recon `--radb-fallback` |
| api.asrank.caida.org | recon-acquisition-search |
| tenant.fyi | **recon-tenant-domains (required)**. Limits: 50 requests per 10 s, 300 live checks per day. |
| crt.sh | subdomain-passive, asm-report, recon-acquisition-search |
| sec.gov, Wikidata, GLEIF | recon-acquisition-search |
| publicsuffix.org | recon-tenant-domains (refreshes the PSL) |

---

## 5. Wordlists, resolvers and data

| Item | Used by | Required? | What you lose without it | Get it | Verify |
|---|---|---|---|---|---|
| **Subdomain wordlist**: SecLists `Discovery/DNS/subdomains-top1million-5000.txt` (also 20000 and 110000) | subdomain-brute, subdomain-orchestrator | **Required** for subdomain-brute, unless the user supplies a wordlist | No brute force. | github.com/danielmiessler/SecLists (clone it or download the single file) | The file exists and is not empty. |
| jhaddix `all.txt` (2M+ entries) | subdomain-brute | Optional | Nothing. Use the SecLists lists instead. | gist.github.com/jhaddix/86a06c5dc309d08580a018c66354a056 | The file exists. |
| **Resolver list**: trickest/resolvers `resolvers.txt` (or `resolvers-trusted.txt`) | subdomain-brute (it downloads the list itself), subdomain-permutations (`--resolvers`), subdomain-orchestrator | Required by subdomain-brute. Optional elsewhere. | Offline fallback: `1.1.1.1`, `8.8.8.8`, `9.9.9.9`, one per line. subperm.py and asm-report have public resolvers built in. | https://raw.githubusercontent.com/trickest/resolvers/main/resolvers.txt | The file is not empty. |
| Public Suffix List `public_suffix_list.dat` | recon-tenant-domains | Bundled in `recon-tenant-domains/scripts/.cache/`; refreshed automatically after 30 days | A heuristic apex detector is used instead, which is less accurate. **Keep the `.cache` dot-folder when you copy or zip the package.** The location can be overridden with `RECON_PSL_CACHE`. | https://publicsuffix.org/list/public_suffix_list.dat | The file contains `===END ICANN DOMAINS===`. |
| In-scope IPv4 CIDR file | cert-recon (Caduceus sweep) | Optional | Steps 4-5 are skipped. | `recon/<project>/asn/cidrs.txt`, produced by **asn-recon** (IPv6 goes to `cidrs-v6.txt`). Confirm it is in scope before use. | One CIDR per line. |
| Subdomain list (input) | subdomain-prober, subdomain-permutations | Required input | - | Produced by subdomain-passive, subdomain-brute or subdomain-orchestrator | One hostname per line. |

Input lists written from Windows PowerShell 5.1 must not have a BOM (`-Encoding utf8` adds one): use
`-Encoding ascii` so dnsx/httpx/subfinder/tlsx read the first line correctly.

---

## 6. Other

| Item | Used by | Required? | What you lose without it | Notes / install | Verify |
|---|---|---|---|---|---|
| **Chromium-based browser** (Chrome, Chromium, Edge or Brave) | asm-report (headless print-to-PDF) | Optional | No PDF. The HTML report can still be printed to PDF from any browser. | Linux: `sudo apt install chromium` (Ubuntu: `chromium-browser` / snap). macOS and Windows: vendor installer (Edge is built into Windows). Override the path with `CHROME_PATH`. | `python3 asm-report/scripts/html_to_pdf.py --help` |
| **Claude Code WebSearch / WebFetch** (or a browser) | recon-acquisition-search (**required** for verified output), apex-discovery | Required for recon-acquisition-search, optional for apex-discovery | recon-acquisition-search stops after the model-knowledge pass and marks its output unverified. apex-discovery caps unsourced candidates at LIKELY. | Built into Claude Code; must be allowed in the session's permissions. | The tools appear in the session. |
| **Claude Code subagents** (Agent/Task tool) | subdomain-orchestrator (runs phase 2 in parallel), recon-acquisition-search (parallel search) | Optional | Phases run one after another in the same session, which is slower. | Built into Claude Code | - |
| **Sibling skills** | subdomain-orchestrator -> subdomain-passive (**required**), subdomain-brute, subdomain-permutations, subdomain-prober (**required**); cert-recon -> asn-recon (CIDR input); apex-discovery merges the `apexes-owned.txt` of every apex-producing skill | As noted | - | All are **in this package**. Install all 12 folders together (see Install below). | - |
| Skill-name aliases | Old names that may appear in your notes | - | - | Renamed: `SubdomainBrute` -> **subdomain-brute**, `SubdomainOrchestrator` -> **subdomain-orchestrator**, `SubdomainPassive` -> **subdomain-passive**, `SubdomainProber` -> **subdomain-prober**. Merged: `recon-ASNs` -> **asn-recon**; `acquisition-recon` -> **recon-acquisition-search**; `SubdomainPermutation` -> **subdomain-permutations**; `armada-asm-report` -> **asm-report**. The live SKILL.md files use the new names only. `attack-surface-orchestrator` (mentioned as optional in apex-discovery) is not in the package and not needed. | - |

### Environment-variable overrides (paths, not secrets)

| Env var | Effect |
|---|---|
| `HTTPX_BIN` | Full path to ProjectDiscovery httpx. Honoured by every skill that runs httpx. |
| `DNSX_BIN` | Full path to dnsx (subdomain-permutations, subdomain-orchestrator) |
| `PD_BIN_DIR` | Folder containing subfinder, dnsx and httpx (asm-report collectors) |
| `CHROME_PATH` | Browser binary for PDF output (asm-report) |
| `RECON_PSL_CACHE` | Location of the Public Suffix List cache file (recon-tenant-domains) |

---

## Install

Copy the **12 skill folders** and `AUDIT-PROMPT.md` (not `_archive/` or `_shared/`) into one of:

- Linux/macOS: `~/.claude/skills/`
- Windows: `%USERPROFILE%\.claude\skills\`
- or a single project's `.claude/skills/`

Each folder name must stay exactly as shipped (lowercase, e.g. `subdomain-brute`). Keep hidden dot-folders such as
`recon-tenant-domains/scripts/.cache/`. **Do not ship `_archive/`**: it holds the author's pre-cleanup originals,
which use old names and would load as duplicate, conflicting skills.

---

## Quick verify (run all of these)

Run from the folder that holds the skill folders. The commands are the same on Linux and macOS.
On Windows, use `py -3` (or `python`) instead of `python3`.

```
python3 --version
node --version
go version
git --version
httpx -version
dnsx -version
subfinder -version
tlsx -version
caduceus -h
python3 subdomain-passive/scripts/check_tools.py
```

If you set `HTTPX_BIN`, check that binary instead: bash `"${HTTPX_BIN:-httpx}" -version`, PowerShell
`$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }; & $httpx -version`.

`check_tools.py` reports which passive engines are installed and which API key variables are set.
It shows only "set" or "not set", never the values.
