---
name: subdomain-permutations
description: Find unknown subdomains by learning the naming conventions in a list of known ones and permuting them (Linux/macOS/Windows). Detects numeric series (o1, web01), environment words (stage, uat, prod), regions, separators and shared vocabulary, generates candidates with the built-in engine plus alterx and dnsgen, resolves them with dnsx (built-in resolver as the fallback) with wildcard filtering, probes the hits with httpx, and reports only new hosts that exist. Missing tools are auto-installed and every step is written to the run ledger. Also the "permute" stage of subdomain-orchestrator (writes <target>-permutations.txt). Use whenever the user has a subdomain list and wants more, asks about permutation/alteration/mutation scanning, mentions altdns, alterx, dnsgen, gotator or ripgen, or says "I have o1 and o2, find the rest", "permute this list" or "find their dev/staging equivalents".
argument-hint: <file of known subdomains | domain> [--domain <apex>] [--project <project>]
---

## Checklist

Work through these items in order and tick each one off as you finish it. Every item is performed on every run.

- [ ] 1. Target and scope: a target (list or domain) is given and the user is authorised to test it. Fix `<apex>`, `<project>` and `<outdir>` (`recon/<project>/subs/<apex>`).
- [ ] 2. Prerequisites and auto-install: check Python 3.8+, Go, `dnsx`, ProjectDiscovery `httpx`, `alterx`, `dnsgen` (and `subfinder` when only a domain was given). Install whatever is missing, re-check, export `DNSX_BIN` / `HTTPX_BIN`.
- [ ] 3. Resolver list: download the trusted resolver list to `<outdir>/resolvers.txt`.
- [ ] 4. Known list: a file, a pasted list saved to `<outdir>/known.txt`, or (only a domain given) a passive `subfinder` run into `<outdir>/known.txt`.
- [ ] 5. Pattern analysis: `subperm.py --analyze-only` (writes `analysis.json` and the normalised `known-clean.txt`).
- [ ] 6. alterx pass, default patterns: `<outdir>/alterx.txt`.
- [ ] 7. alterx pass, target pattern file (`patterns.txt`): `<outdir>/alterx-patterns.txt`.
- [ ] 8. dnsgen pass: `<outdir>/dnsgen.txt` (PowerShell writes it with `-Encoding ascii`).
- [ ] 9. Main run of `scripts/subperm.py`: built-in generator with `--aggressive`, merge of the alterx and dnsgen candidates (`--candidates`), wildcard filtering, resolution with dnsx (primary) or the built-in resolver (fallback), pipeline file names (`<apex>-permutations.txt`).
- [ ] 10. HTTP probe of every new host with ProjectDiscovery httpx (`--http`, same command; `$HTTPX_BIN` honoured): `http.json`.
- [ ] 11. Read `report.md` and `summary.json`: patterns, hits per strategy and per generator, wildcard zones, dangling-CNAME leads, candidates cut by the caps.
- [ ] 12. Rounds 2 and 3: feed the new hosts back in and repeat items 5-11 in `<outdir>/round2`, `<outdir>/round3`; append what they find to `<apex>-permutations.txt`. A round is not run only when the round before it added 0 hosts.
- [ ] 13. Hand off: findings summary, the Performed / Not performed table, and (orchestrator mode) the completion block and the `<target>-*.txt` files.
- [ ] 14. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user.

## Execution rules (mandatory)

- Every checklist item, tool, generator and technique in this skill is mandatory and runs on every run. There are no reduced modes.
- A tool that is missing or broken is installed without asking (commands in Prerequisites), then its version check is re-run and the step is retried.
- If it still fails (install failed, service down, step errored), the run never stops. Write a ledger entry with status `failed` or `not-performed` and the concrete reason and install attempt, tell the user at once in one line, then go on to the next step:
  `NOT PERFORMED: subdomain-permutations / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`
- A step may be left out only because of an objective input fact stated in that step (for example "a known list was supplied", "round 2 added 0 hosts"). That is also logged as `not-performed` with the reason.
- Ledger: one entry per checklist item AND one per tool/generator/resolver inside an item, per target. `--step` starts with the checklist number.
  ```
  python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill subdomain-permutations \
      --target <apex> --step "<N> <short name>" --tool <tool> \
      --status done|done-after-install|failed|not-performed \
      [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  `done` requires the output file to exist; pass `--outputs` and `--count`. A tool that ran and found nothing is `done` with `--count 0`.
- The only two things that stop this skill: no target was given, or the target is not authorised / not in scope.

# Subdomain Permutation Scanning

Known subdomains leak the naming scheme of the rest of the zone. If `o1` exists, `o2` probably does too. If `stage-api` exists, `uat-api` and `prod-api` probably do as well. This skill learns the scheme from a list, generates the hosts it implies with three generators (built-in engine, alterx, dnsgen), resolves them, and probes the ones that exist.

Input from the user (may be empty): `$ARGUMENTS`

`<skill-dir>` below means the folder that contains this SKILL.md. `python3` means `python3` on Linux/macOS and `python` or `py -3` on Windows.

**Output location.** Everything goes under `recon/<project>/subs/<apex>/` (`<project>` defaults to the target's slug, here the root domain; `<apex>` is the root domain being permuted). That is also where subdomain-orchestrator puts it. `<outdir>` below means that folder. An explicit outdir from the user (or the orchestrator's `Output directory:`) always wins. The ledger goes to `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md`; when an explicit outdir is not under a `recon/<project>` folder, use `recon/<project>` in the current directory as `--project-dir`.

## Prerequisites

Go-tool install procedure, used by every Go row in the table (try in this order, log each attempt):

1. `go install -v <module>@latest`, then put `$(go env GOPATH)/bin` on PATH (bash: `export PATH="$(go env GOPATH)/bin:$PATH"`; PowerShell: `$env:Path = "$(go env GOPATH)\bin;$env:Path"`).
2. If `go` itself is missing, install Go, then repeat 1:
   - Windows: `winget install -e --id GoLang.Go --silent --accept-source-agreements --accept-package-agreements` (else `scoop install go`, else `choco install golang -y`), then `$env:Path += ';C:\Program Files\Go\bin'`
   - macOS: `brew install go`
   - Linux: `sudo -n apt-get install -y golang-go` (or `sudo -n dnf install -y golang` / `sudo -n pacman -S --noconfirm go`); if `sudo -n` fails, tarball into `$HOME`:
     `A=$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/'); V=$(curl -fsSL 'https://go.dev/VERSION?m=text' | head -1); mkdir -p "$HOME/.local" && curl -fsSL "https://go.dev/dl/$V.linux-$A.tar.gz" | tar -C "$HOME/.local" -xz && export PATH="$HOME/.local/go/bin:$PATH"`
3. If Go cannot be installed, download the tool's release binary into `recon/<project>/.tools/` and call it by full path:
   ```bash
   T=<tool>; D=recon/<project>/.tools; O=$(uname -s | tr A-Z a-z | sed 's/darwin/macos/'); A=$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')
   U=$(curl -fsSL https://api.github.com/repos/projectdiscovery/$T/releases/latest | grep -io "https://[^\"]*_${O}_${A}\.zip" | head -1)
   mkdir -p $D && curl -fsSL "$U" -o $D/$T.zip && unzip -o -q $D/$T.zip $T -d $D && chmod +x $D/$T
   ```
   ```powershell
   $t='<tool>'; $d='recon/<project>/.tools'; New-Item -ItemType Directory -Force $d | Out-Null
   $a = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {'arm64'} else {'amd64'}
   $u = ((Invoke-RestMethod "https://api.github.com/repos/projectdiscovery/$t/releases/latest").assets | Where-Object name -like "*_windows_$a.zip" | Select-Object -First 1).browser_download_url
   Invoke-WebRequest $u -OutFile "$d/$t.zip" -UseBasicParsing; Expand-Archive "$d/$t.zip" $d -Force
   ```

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3.8+ | `python3 --version` (Windows: `py -3 --version` or `python --version`) | Windows: `winget install -e --id Python.Python.3.12 --silent --accept-source-agreements --accept-package-agreements`; macOS: `brew install python`; Linux: `sudo -n apt-get install -y python3 python3-pip` (or dnf / pacman) | Log not-performed with reason, tell the user, continue. Lost: the built-in generator, dnsgen, the built-in resolver, the report and `ledger.py` (append the ledger lines to `recon/<project>/RUN-LOG.md` by hand). Still run items 6-7 and resolve directly: `dnsx -l <outdir>/alterx.txt -a -silent -wd <apex> -o <outdir>/<apex>-permutations.txt`. |
| Go toolchain | `go version` | Procedure step 2 above | Log not-performed with reason, tell the user, continue with release binaries (procedure step 3). |
| `dnsx` (primary resolver) | bash: `"${DNSX_BIN:-dnsx}" -version`; PowerShell: `$dnsx = if ($env:DNSX_BIN) { $env:DNSX_BIN } else { 'dnsx' }; & $dnsx -version` | Go procedure, module `github.com/projectdiscovery/dnsx/cmd/dnsx` | Log not-performed with reason, tell the user, continue. Lost: nothing in coverage; the built-in async UDP resolver takes over (slower, about 400 queries/sec). |
| `httpx` (ProjectDiscovery) | bash: `"${HTTPX_BIN:-httpx}" -version`; PowerShell: `$httpx = if ($env:HTTPX_BIN) { $env:HTTPX_BIN } else { 'httpx' }; & $httpx -version`. The output must mention ProjectDiscovery; the Python `httpx` package installs a CLI with the same name, which is not this tool. | Go procedure, module `github.com/projectdiscovery/httpx/cmd/httpx` | Log not-performed with reason, tell the user, continue. Lost: `http.json` (status, title, tech); hosts are reported as resolving only. |
| `alterx` | `alterx -version` | Go procedure, module `github.com/projectdiscovery/alterx/cmd/alterx` | Log not-performed with reason, tell the user, continue. Lost: the alterx candidates of items 6 and 7. |
| `dnsgen` | `dnsgen --help` | `pipx install dnsgen`, else `python3 -m pip install --user dnsgen` (Windows: `py -3 -m pip install --user dnsgen`). If `dnsgen` is then not on PATH, call it by full path from the pip user scripts folder (`python3 -m site --user-base` + `/bin`; Windows: the `Scripts` folder beside `py -3 -m site --user-site`). | Log not-performed with reason, tell the user, continue. Lost: the dnsgen candidates of item 8. |
| `subfinder` (needed when only a domain was given) | `subfinder -version` | Go procedure, module `github.com/projectdiscovery/subfinder/v2/cmd/subfinder` | Log not-performed with reason, tell the user, continue with the apex as the only known host. Lost: almost all pattern learning; the run rests on the common-label and group word lists. |
| Resolver list | `<outdir>/resolvers.txt` exists and is not empty | Item 3 download (curl / Invoke-WebRequest / python urllib) | Log failed with reason, tell the user, continue without `--resolvers`. Lost: nothing in coverage; the built-in public resolvers (1.1.1.1, 8.8.8.8, 9.9.9.9 and others) are used. |

After every install, re-run the tool's Check command. When a binary was installed outside PATH (GOPATH bin, `.tools`), export its full path so the script finds it: `DNSX_BIN=<path to dnsx>` and `HTTPX_BIN=<path to ProjectDiscovery httpx>` (bash `export VAR=...`; PowerShell `$env:VAR = '...'`). The script uses `$HTTPX_BIN` if set, else `httpx` on PATH, and the same for `DNSX_BIN`; it rejects a same-named binary that is not ProjectDiscovery's.

## Step 1: Target and scope

Take the file path, domain, or pasted list from `$ARGUMENTS` or the conversation. If there is no target at all, stop and ask for one. Only run this against targets the user is authorised to test; if the target is not authorised or not in scope, stop. Generation is offline. Resolution sends DNS queries for hosts that mostly do not exist, and that is noisy in the target's authoritative DNS logs. If the target is a third party, say so in one sentence, then proceed.

Fix `<apex>` (the root domain), `<project>` and `<outdir>`, and create `<outdir>` (bash `mkdir -p <outdir>`; PowerShell `New-Item -ItemType Directory -Force <outdir> | Out-Null`). Ledger: `--step "1 target and scope"`.

## Step 2: Prerequisites and auto-install

Run every Check in the Prerequisites table. For each one that fails, run its Auto-install, re-check, and set `DNSX_BIN` / `HTTPX_BIN` where needed. Do not ask before installing. Ledger: one entry per tool (`--step "2 prerequisites" --tool python|go|dnsx|httpx|alterx|dnsgen|subfinder`), status `done`, `done-after-install` (with `--install`), or `failed` (with `--reason` and `--install`) plus the NOT PERFORMED line. `subfinder` is checked and installed when only a domain was given; with a supplied list its entry is `not-performed`, reason "known list supplied".

## Step 3: Resolver list

Download the trusted resolver list (a short list of vetted public resolvers) and pass it to the main run with `--resolvers`:

```bash
curl -fsSL https://raw.githubusercontent.com/trickest/resolvers/main/resolvers-trusted.txt -o <outdir>/resolvers.txt
```
PowerShell: `Invoke-WebRequest https://raw.githubusercontent.com/trickest/resolvers/main/resolvers-trusted.txt -OutFile <outdir>/resolvers.txt -UseBasicParsing`

If the download fails or the file is empty, retry once with `python3 -c "import urllib.request,sys; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])" <url> <outdir>/resolvers.txt`. If that fails too, log `failed`, tell the user, and leave `--resolvers` out of the commands below (a `--resolvers` value that is not an existing file is read as a comma list of IPs). Ledger: `--step "3 resolver list" --outputs <outdir>/resolvers.txt --count <lines>`.

## Step 4: Get the known list

- **A file of subdomains**: use it directly. Any format works: bare hosts, URLs, `host:port`, `*.host`, mixed junk, UTF-8 with or without a BOM. Scheme, path, port and wildcard prefixes are stripped. IPs, comments and malformed lines are dropped.
- **A pasted list in chat**: write it to `<outdir>/known.txt` first (from PowerShell use `-Encoding ascii`; the script also accepts a BOM).
- **Only a domain, no list**: enumerate passively with `subfinder` (API keys go in its provider config or environment, never on the command line). Say what you are doing; passive enumeration of a target the user named needs no further permission.
  ```bash
  subfinder -d <apex> -all -silent -o <outdir>/known.txt
  ```
  (same command in PowerShell). If subfinder could not be installed or returns nothing, write the apex alone to `<outdir>/known.txt`, log subfinder as `failed` / `done --count 0`, tell the user, and continue.
- **Several root domains in one file**: the script takes the most common registrable domain as the root and leaves the rest out (the count is printed). Run the whole checklist once per root with `--domain`, each root in its own `recon/<project>/subs/<root>` folder, when the user named more than one root.

`<input>` below is this file. Ledger: `--step "4 known list" --tool input-file|subfinder --outputs <input> --count <lines>`; when a list was supplied, also `--tool subfinder --status not-performed --reason "known list supplied"`.

## Step 5: Pattern analysis

```bash
python3 <skill-dir>/scripts/subperm.py <input> --domain <apex> --out <outdir> --analyze-only
```

No DNS is sent. It prints the learned pattern JSON and writes two files into `<outdir>`: `analysis.json` (token frequencies, numeric series, matched word groups, separator usage) and `known-clean.txt` (the in-scope input hosts, normalised, one per line, no BOM). `known-clean.txt` is the input for alterx and dnsgen. Read the analysis: numeric series and word groups tell you which in-house words belong in `patterns.txt` (step 7). Ledger: `--step "5 pattern analysis" --tool subperm.py --outputs <outdir>/analysis.json <outdir>/known-clean.txt --count <in_scope_hosts>`.

## Step 6: alterx, default patterns

```bash
alterx -l <outdir>/known-clean.txt -silent -o <outdir>/alterx.txt
```
(same command in PowerShell). Ledger: `--step "6 alterx default" --tool alterx --outputs <outdir>/alterx.txt --count <lines>`.

## Step 7: alterx, target pattern file

Write `<outdir>/patterns.txt` with the patterns below, plus one line per in-house word seen in step 5 (for example `{{sub}}-<word>.{{suffix}}`). `{{sub}}` is the leftmost label of each input host, `{{suffix}}` is the rest of the hostname, and `{{word}}` / `{{number}}` are alterx payloads.

```
{{sub}}-{{number}}.{{suffix}}
{{sub}}{{number}}.{{suffix}}
staging-{{sub}}.{{suffix}}
{{sub}}-prod.{{suffix}}
{{sub}}-api.{{suffix}}
{{word}}-{{number}}.{{suffix}}
```

Write it with your file-writing tool, or bash `printf '%s\n' '<pattern 1>' '<pattern 2>' ... > <outdir>/patterns.txt`, or PowerShell `'<pattern 1>','<pattern 2>' | Set-Content -Encoding ascii <outdir>/patterns.txt`. Then:

```bash
alterx -l <outdir>/known-clean.txt -p <outdir>/patterns.txt -silent -o <outdir>/alterx-patterns.txt
```
Ledger: `--step "7 alterx pattern file" --tool alterx --outputs <outdir>/alterx-patterns.txt --count <lines>`.

## Step 8: dnsgen

bash:
```bash
dnsgen <outdir>/known-clean.txt > <outdir>/dnsgen.txt
```
PowerShell (in Windows PowerShell 5.1 `>` writes UTF-16, so never use it here):
```powershell
dnsgen <outdir>/known-clean.txt | Set-Content -Encoding ascii <outdir>/dnsgen.txt
```
Ledger: `--step "8 dnsgen" --tool dnsgen --outputs <outdir>/dnsgen.txt --count <lines>`.

As a rough guide, 100 input subdomains give about 10K alterx/dnsgen permutations and 1,000 give about 100K. The main run takes at most 500,000 new candidates from each external file (`--max-external`); anything cut is counted in `summary.json` and goes into the final report.

## Step 9: Main run (generate, merge, wildcard-filter, resolve)

```bash
python3 <skill-dir>/scripts/subperm.py <input> --domain <apex> --out <outdir> \
    --aggressive --http --pipeline-names --resolvers <outdir>/resolvers.txt \
    --candidates <outdir>/alterx.txt --candidates <outdir>/alterx-patterns.txt --candidates <outdir>/dnsgen.txt
```
PowerShell: the same on one line with `python` (or `py -3`). Pass `--project <project>` instead of `--out` to get the default folder with a project slug that differs from the apex. A `--candidates` file that does not exist (its generator was not performed) is reported in `summary.json` and the run goes on. Use `-` as `<input>` to read the list from stdin. Run in the background when the candidate count is very large.

What this one command does:

- **Built-in generator** (always): all strategies in "How the generator works", with `--aggressive`. Capped at `--max` (default 50000), best-ranked first.
- **Merge**: in-scope, not-yet-known hosts from the three external files are added after the built-in candidates and tagged `external-alterx`, `external-alterx-patterns`, `external-dnsgen`.
- **Resolution, primary: dnsx** (`DNSX_BIN` or PATH; `-a -cname -resp -json -rl <--rate> -wd <apex>`, plus `-r <resolvers>`). Wildcards are filtered by dnsx.
- **Resolution, fallback: built-in async UDP resolver**. Used automatically when dnsx is not found, cannot be started, or exits non-zero without output. It detects wildcard DNS per zone with random labels and drops answers that match. The script prints the reason and writes it to `summary.json` (`resolver`, `resolver_fallback_reason`). If dnsx hangs or returns clearly broken output, re-run the command with `--no-dnsx` and log both attempts.
- Known input hosts are never reported. Results go to `resolved.txt`, `resolved.json`, `<apex>-permutations.txt`, `<apex>-new-from-permutations.txt`, `report.md`, `summary.json`.

Ledger entries for this step (counts come from `<outdir>/summary.json`):

| `--step` | `--tool` | Status / count |
|---|---|---|
| `9 built-in generator` | `subperm.py` | `done`, `--outputs <outdir>/candidates.txt --count <candidate_sources.builtin>` |
| `9 merge external candidates` | `subperm.py` | `done`, `--count` = sum of the `external-*` values; put per-file counts and any `error` / `dropped_by_max_external` in `--reason` |
| `9 dnsx resolution` | `dnsx` | `done` with `--outputs <outdir>/resolved.txt --count <resolved>` when `resolver` is `dnsx`; otherwise `failed` / `not-performed` with `resolver_fallback_reason` and the install attempt |
| `9 built-in resolver (fallback)` | `subperm.py` | Only when `resolver` is `builtin`: `done`, `--outputs <outdir>/resolved.txt --count <resolved>` |
| `9 wildcard filtering` | `dnsx -wd` or `subperm.py` | `done`; name the wildcard zones in `--reason` when there are any |
| `9 pipeline files` | `subperm.py` | `done`, `--outputs <outdir>/<apex>-permutations.txt --count <resolved>` |

If the script itself exits non-zero (input missing, empty, or no hosts under `<apex>`), it has already written empty `<apex>-permutations*.txt` files so a later merge still works. Log the step as `failed` with the script's message, tell the user, and continue to step 13.

All script flags (checked against `subperm.py --help`):

```
input                  file of known subdomains, or - for stdin
--domain <apex>        force the root domain (needed for mixed-root files)
--out DIR              output directory (default recon/<project>/subs/<apex>)
--project NAME         project slug used in the default output path (default: the root domain)
--aggressive           wider token recombination and affixing; always passed by this skill
--http                 probe every resolved host with ProjectDiscovery httpx; always passed
--pipeline-names       also write <root>-permutations-raw.txt, <root>-permutations.txt,
                       <root>-new-from-permutations.txt and print the completion block; always passed in round 1
--candidates FILE      extra candidate hosts from an external generator; repeatable
--max-external N       cap of new candidates taken from each --candidates file (default 500000)
--max N                cap of built-in candidates, best-ranked first (default 50000)
--wordlist FILE        extra words used as prefixes, suffixes and new labels; pass it whenever the
                       user supplied a wordlist or target jargon list
--resolvers a,b,c      resolvers (file path or comma list; also passed to dnsx as -r)
--rate N               dnsx rate limit (default 1000)
--concurrency N        built-in resolver in-flight queries (default 150)
--timeout S            built-in resolver timeout (default 3.0)
--retries N            built-in resolver retries (default 2)
--analyze-only         step 5: write analysis.json and known-clean.txt, print the analysis, stop
--no-dnsx              resolve with the built-in resolver only (used only as the forced fallback above)
--no-resolve           write candidates only; never used by this skill, every run resolves
```

## Step 10: HTTP probe (httpx)

`--http` in the step 9 command probes every new host with ProjectDiscovery httpx (`HTTPX_BIN` or PATH): status code, title, tech, following redirects. Output: `<outdir>/http.json` and the "HTTP probe" table in `report.md`. Read `http_probe` in `summary.json` and log it:

| `http_probe` | Ledger entry `--step "10 http probe" --tool httpx` |
|---|---|
| `done` | `done`, `--outputs <outdir>/http.json --count <http_rows>` |
| `no-resolved-hosts` | `not-performed`, reason "0 new hosts resolved" |
| `httpx-not-found` | Install httpx (Prerequisites), set `HTTPX_BIN`, re-run the step 9 command. If it is still not found: `not-performed` with reason and install attempt, NOT PERFORMED line, continue. |
| `failed: ...` | `failed` with that reason, NOT PERFORMED line, continue |

## Step 11: Read the report

The output directory now contains:

| File | Contents |
|---|---|
| `report.md` | Learned patterns, candidates and hits per strategy, the new-hosts table, the HTTP probe table, dangling-CNAME flags, next steps |
| `summary.json` | Counts per generator (`candidate_sources`, `resolved_by_source`), candidates cut by `--max` / `--max-external`, resolver used and fallback reason, HTTP probe status |
| `resolved.txt` | New hosts that resolve, one per line. Known input hosts are never included. |
| `resolved.json` | Same, plus IPs, CNAME and wildcard flag |
| `<apex>-permutations.txt` | The deliverable: resolved new hosts (round 1, plus rounds 2-3 after step 12) |
| `<apex>-new-from-permutations.txt` | Same content, the file name the orchestrator's completion block points to |
| `<apex>-permutations-raw.txt`, `candidates.txt` | Every candidate, best-ranked first, external ones last |
| `http.json` | httpx result per live URL |
| `analysis.json`, `known-clean.txt` | The naming analysis and the normalised input |
| `alterx.txt`, `alterx-patterns.txt`, `dnsgen.txt`, `patterns.txt`, `resolvers.txt` | Inputs produced by steps 3 and 6-8 |

Read `report.md` and `summary.json` in full. Note the wildcard zones, every "Worth a manual look" CNAME lead, which strategy and which generator produced the hits, and any cut counts. Ledger: `--step "11 read report" --tool report.md --outputs <outdir>/report.md <outdir>/summary.json --count <dangling leads>`.

## Step 12: Rounds 2 and 3

Newly found hosts carry naming information that the first pass did not have, so the results are always fed back in. Rule: run round 2 when round 1 resolved at least 1 new host; run round 3 when round 2 resolved at least 1; there are at most 3 rounds. A round that is not run is logged `not-performed` with reason "round <n-1> added 0 hosts".

For round 2 (round 3 is the same with `known3.txt`, built from `known2.txt` and `round2/resolved.txt`, and `<outdir>/round3`):

bash:
```bash
cat <outdir>/known-clean.txt <outdir>/resolved.txt | sort -u > <outdir>/known2.txt
```
PowerShell:
```powershell
Get-Content <outdir>/known-clean.txt, <outdir>/resolved.txt | Sort-Object -Unique | Set-Content -Encoding ascii <outdir>/known2.txt
```

Then repeat steps 5-11 with `<input>` = `<outdir>/known2.txt` and every output path under `<outdir>/round2` (`--out <outdir>/round2`, `round2/alterx.txt`, `round2/alterx-patterns.txt`, `round2/dnsgen.txt`; reuse `<outdir>/patterns.txt` and `<outdir>/resolvers.txt`). Leave `--pipeline-names` out in rounds 2 and 3. Round folders are subfolders of `<outdir>`, not siblings under `subs/`, so they are not mistaken for another apex.

Append each round's new hosts to the deliverables (they are new by construction, since the round's known list already held everything found before):

bash: `cat <outdir>/round2/resolved.txt | tee -a <outdir>/<apex>-permutations.txt >> <outdir>/<apex>-new-from-permutations.txt`
PowerShell: `Get-Content <outdir>/round2/resolved.txt | Add-Content -Encoding ascii <outdir>/<apex>-permutations.txt; Get-Content <outdir>/round2/resolved.txt | Add-Content -Encoding ascii <outdir>/<apex>-new-from-permutations.txt`

Ledger: the same entries as steps 5-11, with the step written as `"12 round2 / 6 alterx default"`, `"12 round2 / 9 dnsx resolution"` and so on, plus one `"12 round2"` entry with `--outputs <outdir>/round2/resolved.txt --count <new hosts>`.

## Step 13: Hand off and final report

Report to the user:

- The new hosts first, grouped by type (non-prod, admin, infra), with HTTP status and title from `http.json` where there is one. The total is the line count of `<outdir>/<apex>-permutations.txt`.
- The patterns and the generator (built-in strategy, alterx, alterx pattern file, dnsgen) that produced them, and what each round added.
- Everything flagged in "Worth a manual look". A flag is a lead to verify, never a confirmed finding.
- Wildcard zones, the resolver that was used, and candidates cut by `--max` / `--max-external`.
- A **Performed / Not performed** table taken from the ledger (`recon/<project>/run-ledger.jsonl`, entries of this skill and target), one row per tool and technique:

  | Step | Tool / technique | Status | Count | Reason / install attempt |
  |---|---|---|---|---|
  | 2 prerequisites | dnsx | done-after-install | | `go install ...` -> ok |
  | 6 alterx default | alterx | done | 8,412 | |
  | 9 dnsx resolution | dnsx | failed | | dnsx exit code 1: ...; fallback used |
  | ... | ... | ... | ... | ... |

  It lists every row: Python, Go, dnsx, httpx, alterx (both passes), dnsgen, subfinder, resolver list, pattern analysis, built-in generator, merge, dnsx resolution, built-in resolver fallback (when it ran), wildcard filtering, HTTP probe, report, each round.
- Do not paste `candidates.txt`.

**Orchestrator mode** (subdomain-orchestrator "permute" stage). When called as the permutation agent with this input:

```
Target: <target>
Input subdomains: <path to existing subdomains, e.g. <target>-passive-all.txt>
Output directory: <outdir>
```

run the same checklist, items 1-14, with `<apex>` = `<target>`, `<input>` = the given file and the given `<outdir>` (normally `recon/<project>/subs/<target>`). Do not ask questions. The files the orchestrator reads are in `<outdir>`:
- `<target>-permutations-raw.txt`: generated candidates of round 1 (unresolved)
- `<target>-permutations.txt`: resolved new hosts of all rounds. The orchestrator merges this exact file into `<target>-all-subdomains.txt`.
- `<target>-new-from-permutations.txt`: only the new discoveries. The content is the same as the previous file, because known hosts are already excluded.

Finish with this completion block (the script prints the round 1 version to stderr; give the totals over all rounds, with `Permutations generated` = the sum of `candidates` over the rounds) followed by the Performed / Not performed table:

```
=== Permutation Scan Complete ===
Target: <target>
Input subdomains: {input_count}
Permutations generated: {raw_count}
Resolved: {resolved_count}
NEW discoveries: {new_count}

Output: {output_dir}/<target>-new-from-permutations.txt
```

If the input file is missing, empty, or holds no hosts under `<target>`, the script exits non-zero after writing empty `<target>-permutations*.txt` files, so the orchestrator's merge still works. Report 0 new discoveries and give the reason.

Ledger: `--step "13 hand off" --outputs <outdir>/<apex>-permutations.txt --count <total new hosts>`.

## Step 14: Ledger check

Open `recon/<project>/RUN-LOG.md` (or `run-ledger.jsonl`) and confirm there is an entry for every checklist item 1-13 and for every tool inside them: python, go, dnsx, httpx, alterx (two passes), dnsgen, subfinder, resolver list, built-in generator, merge, dnsx resolution, built-in resolver when it ran, wildcard filtering, HTTP probe, each round. Add any entry that is missing. Then list every `failed` and `not-performed` entry to the user, with its reason and install attempt, even if it was already announced during the run. Finish with `--step "14 ledger check" --status done --count <failed + not-performed entries>`.

## How the generator works

The script takes the part of each known host left of the root domain and splits it into labels. It splits each label into tokens on `-`, `_` and letter/digit boundaries, and tracks every token by its depth. Strategies run in priority order, so `--max` truncates the weakest ones first:

| Priority | Strategy | Example |
|---|---|---|
| 1 | **numeric-series**: walks any trailing number, preserving zero-pad width | `o1` -> `o0`, `o2`...`o7`, `o10`; `web01` -> `web02`, `web03`, `web10` |
| 1-2 | **env-swap / region-swap**: substitutes a token for its siblings in a curated group | `stage-api` -> `uat-api`, `prd-api`, `preprod-api`; `us-east-1.cdn` -> `eu-west-1.cdn` |
| 3 | **numeric-word**: spelled-out ordinals | `nodeone` -> `nodetwo` |
| 4 | **separator-variant**: re-joins and reorders tokens in the other ways the org might have written them | `dev-api` -> `dev.api`, `devapi`, `api-dev` |
| 4-5 | **numeric-append** (with `--aggressive`), **depth-flatten** | `portal` -> `portal1`; `dev.internal` -> `dev-internal` |
| 5-6 | **standalone-word / group-standalone**: high-value labels, plus the missing siblings of every group seen | `vpn`, `jenkins`, `grafana`, `preprod` |
| 6 | **token-recombination**: swaps a token for another one seen at the same depth | `stage-api` + `portal` -> `stage-portal` |
| 7-9 | **affix**: observed vocabulary and common words used as a prefix, a suffix, or a new left label on every known host | `api` -> `dev-api`, `api-uat`, `internal.api` |
| 10 | **external-\***: candidates from alterx and dnsgen passed with `--candidates` | whatever those tools generate |

The word groups are at the top of `scripts/subperm.py`, in `WORD_GROUPS`, `ENV_META`, `REGION_GROUPS` and `COMMON_LABELS`. They cover environments, regions, tiers, roles, and cloud/CI/monitoring stacks. When a target uses in-house jargon (a client codename, a product prefix, an internal region scheme), put it in `patterns.txt` (step 7) and in a `--wordlist` file for this run; for jargon that will be reused across runs, add it to these lists (a one-line edit).

Wildcard zones produce a short, accurate list instead of thousands of false hits, and the report names the wildcarded zones. CNAMEs that point off-domain are flagged. For providers associated with subdomain takeover (S3, CloudFront, Azure, Heroku, GitHub Pages, Netlify, Vercel, Zendesk, Statuspage and others), the flag names the provider. A flag is a lead to verify, never a confirmed finding, so describe it that way.

## Notes and limits

- Hosts already in the input are never reported as new.
- No answer or NXDOMAIN does not prove a host is absent: with split-horizon DNS, internal-only names resolve nowhere public. `candidates.txt` is still useful as a wordlist for internal recon.
- A host that resolves is not necessarily reachable. Call a host "live" only when `http.json` has a row for it.
- This finds names that follow the existing convention. It will not find unrelated one-off names. Passive enumeration, certificate transparency and JavaScript endpoint scraping find those. The methods complement each other: run them first and feed the union in here.
