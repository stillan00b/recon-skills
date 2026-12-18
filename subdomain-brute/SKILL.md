---
name: subdomain-brute
description: DNS brute-force subdomain enumeration with dnsx and a wordlist, on Linux, macOS or Windows. USE WHEN the user wants to brute force, bruteforce, guess or wordlist-enumerate subdomains of a target domain via mass DNS resolution. Every step is mandatory and logged to the run ledger - auto-installs dnsx when missing, auto-downloads the SecLists top-20000 wordlist when none is given, fetches fresh public resolvers (with a logged fallback), runs a wildcard DNS check, brute forces, then filters wildcard noise. Writes <target>-brute.txt to recon/<project>/subs/<target> by default; also run by subdomain-orchestrator once per owned apex. A missing tool or failed step is logged as not-performed and reported, and the run continues.
---

## Checklist

Run these in order for each target:

- [ ] 1. Collect inputs: `<target>` apex domain (authorised / in scope), `<project>`, `<outdir>` (default `recon/<project>/subs/<target>`; an outdir passed by the user or subdomain-orchestrator wins) and `<wordlist>` path when one was given. Never ask for a wordlist.
- [ ] 2. Prerequisite check and auto-install: Python 3 (`python --version` / `python3 --version`) and dnsx (`dnsx -version`); install whatever is missing (dnsx: `go install`, then release binary via `scripts/get_dnsx.py`, then install Go and retry), re-run the version check
- [ ] 3. Create `<outdir>`
- [ ] 4. Wordlist: use the given `<wordlist>`; when none was given (or the given file does not exist) download SecLists `Discovery/DNS/subdomains-top1million-20000.txt` to `<outdir>/wordlist.txt`
- [ ] 5. Resolvers: download trickest `resolvers.txt` to `<outdir>/resolvers.txt`; fallback 1 trickest `resolvers-trusted.txt`; fallback 2 the public resolvers `1.1.1.1` / `8.8.8.8` / `9.9.9.9` (each attempt logged)
- [ ] 6. Count wordlist entries and resolvers
- [ ] 7. Wildcard check: resolve three random non-existent labels under `<target>` with dnsx, save `<outdir>/wildcard-check.txt`
- [ ] 8. dnsx brute force (`-d <target> -w <wordlist> -a -resp`) writing `<outdir>/<target>-brute-raw.txt`; fallback list mode (`-l <outdir>/brute-targets.txt`) when the primary form fails
- [ ] 9. Wildcard filtering: (a) `scripts/wildcard_filter.py` removes hosts that only return the wildcard IPs and writes `<outdir>/<target>-brute.txt`; (b) dnsx `-wd <target>` pass over the result when the zone has wildcard DNS
- [ ] 10. Count resolved subdomains and sanity-check the result (empty output, count close to the wordlist size)
- [ ] 11. Print the final report with the Performed / Not performed table and hand `<target>-brute.txt` to the next recon step
- [ ] 12. Ledger check: every step and tool above has a ledger entry; report all failed / not-performed entries to the user

## Execution rules (mandatory)

- Every step, tool and technique in the checklist is performed on every run, for every target. Nothing is left out by choice.
- A step is only conditional on an objective input fact stated in that step (for example "target has no wildcard DNS"). When that fact blocks it, log it as `not-performed` with the fact as the reason.
- Missing or broken tool: install it without asking, using the Auto-install column in Prerequisites, re-run the version check, retry the step (status `done-after-install`).
- Still failing (install failed, download failed, service down, step errored): (a) write a ledger entry `failed` or `not-performed` with the concrete reason and the install attempt, (b) tell the user at once in one line: `NOT PERFORMED: subdomain-brute / <step> / <tool>: <reason>; install tried: <cmd> -> <result>`, (c) continue with the next step. Never stop the run for this.
- Ledger command (one entry per checklist step and one per tool / source / technique inside a step, per target; `--step` starts with the checklist number):
  ```
  python3 <skill-dir>/scripts/ledger.py --project-dir recon/<project> --skill subdomain-brute --target <target> --step "<N> <short name>" --tool <tool> --status done|done-after-install|failed|not-performed [--reason "..."] [--install "<cmd> -> <result>"] [--outputs <file> ...] [--count <n>]
  ```
  (Windows: `py -3` or `python`.) It appends to `recon/<project>/run-ledger.jsonl` and `recon/<project>/RUN-LOG.md`.
- `done` requires the output file to exist: pass `--outputs` and `--count`. A tool that ran and found nothing is `done` with `--count 0`, not a failure.
- Only two things stop the skill: no target given, or the target is not authorised / in scope.

## Purpose

Discover subdomains that passive sources miss by generating `<word>.<target>` candidates from a wordlist and resolving them in bulk against a list of public resolvers with [dnsx](https://github.com/projectdiscovery/dnsx). Only run this against targets the user is authorised to test.

In the recon funnel this is a phase-2 step of subdomain-orchestrator (run once per owned apex, normally the apexes in `recon/<project>/apexes-owned.txt`); it can also be run on its own.

## Input

```
Target: <target>            registrable apex domain to brute force (required)
Project: <project>          recon project name (default: slug of the target company or root domain)
Output directory: <outdir>  default: recon/<project>/subs/<target>
Wordlist: <wordlist>        path to a subdomain wordlist; when absent the SecLists top-20000 list is downloaded (step 4)
```

An explicit output directory from the user, or the one subdomain-orchestrator passes in, always wins over the default. When called by subdomain-orchestrator, write into the same `<outdir>` it uses so it finds `<target>-brute.txt` there.

## Prerequisites

| Need | Check | Auto-install (per OS) | If it still fails |
|---|---|---|---|
| Python 3 (ledger, downloads, counts, wildcard filter) | `python --version` or `python3 --version` (Windows also `py -3 --version`) | Windows: `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements` (else `scoop install python` / `choco install -y python`). macOS: `brew install python`. Linux: `sudo -n apt-get install -y python3` (or `sudo -n dnf install -y python3` / `sudo -n pacman -S --noconfirm python`). Re-run the check. | Log not-performed with reason, tell the user, continue. Lost: `ledger.py` and `wildcard_filter.py` cannot run, so do downloads with `curl -sL <url> -o <file>` (PowerShell: `curl.exe`), counts with `wc -l` / `(Get-Content <file>).Count`, and list every step's status in the chat report instead of the ledger; step 9a is not performed. |
| dnsx (ProjectDiscovery) | `dnsx -version` (also try `$(go env GOPATH)/bin/dnsx`, `recon/<project>/.tools/dnsx`, `~/.local/bin/dnsx`; `.exe` on Windows) | Try in this order, any OS: 1) `go install -v github.com/projectdiscovery/dnsx/cmd/dnsx@latest`, then use `$(go env GOPATH)/bin/dnsx`. 2) Prebuilt release binary: `python <skill-dir>/scripts/get_dnsx.py --dest recon/<project>/.tools` (prints the full path; source https://github.com/projectdiscovery/dnsx/releases/latest). 3) Install Go, then repeat 1: Windows `winget install -e --id GoLang.Go --accept-source-agreements --accept-package-agreements`; macOS `brew install go`; Linux `sudo -n apt-get install -y golang-go` (or `sudo -n dnf install -y golang` / `sudo -n pacman -S --noconfirm go`, or unpack the tarball from https://go.dev/dl/ into `$HOME/go-dist` and use `$HOME/go-dist/go/bin/go`). Re-run `<dnsx> -version`. | Log not-performed with reason, tell the user, continue. Lost: steps 7, 8, 9b cannot run and no brute-force subdomains are produced for this target (each of those steps gets its own not-performed entry with reason "dnsx unavailable"). |
| Go (install route for dnsx only) | `go version` | See dnsx row, route 3. Only attempted when dnsx is missing. | Covered by the dnsx row (release-binary route does not need Go). |
| Subdomain wordlist | given `<wordlist>` exists and is non-empty | Download https://raw.githubusercontent.com/danielmiessler/SecLists/master/Discovery/DNS/subdomains-top1million-20000.txt to `<outdir>/wordlist.txt` (step 4) | Log not-performed with reason, tell the user, continue. Lost: step 8 has no candidates, so steps 8-9 are not performed. |
| DNS resolver list | `<outdir>/resolvers.txt` exists and is non-empty | Download https://raw.githubusercontent.com/trickest/resolvers/main/resolvers.txt, then `resolvers-trusted.txt` from the same repository, then write the public fallback list (step 5) | The public fallback is written locally and cannot fail short of a disk error; log which source was used. Lost with the fallback: speed and resolver diversity (lower `-t` to 25). |

No API keys are needed. `<dnsx>` below means the dnsx binary that passed the version check (plain `dnsx` when it is on PATH, otherwise its full path). On Linux/macOS use `python3` wherever `python` appears below if `python` is not Python 3. `<skill-dir>` is this skill's folder.

## Workflow

Commands use forward slashes and work in bash, zsh and PowerShell unless a variant is shown. Replace `<target>`, `<project>`, `<wordlist>`, `<outdir>`, `<dnsx>` and `<skill-dir>` with real values. After each step write its ledger entries (see Execution rules); the entries each step needs are listed at the end of the step.

Every list dnsx reads (`resolvers.txt`, `brute-targets.txt`, `wildcard-probes.txt`, the wordlist) must be plain text without a BOM. The Python commands below write ASCII/UTF-8 without a BOM and with LF line endings. If you build or edit one of these lists in Windows PowerShell 5.1, do not use `-Encoding utf8` (it adds a BOM, which corrupts the first entry); use `Set-Content -Encoding ascii <file>` or `[IO.File]::WriteAllLines(<file>, $lines, (New-Object Text.UTF8Encoding($false)))` (give `WriteAllLines` an absolute path; .NET does not follow the PowerShell current location).

### 1. Collect inputs

Resolve `<target>`, `<project>`, `<outdir>` and note whether a `<wordlist>` path was given. Stop only when there is no target or the target is not authorised / in scope. Do not ask the user for a wordlist: step 4 handles it.

Ledger: `--step "1 inputs" --tool agent --status done`.

### 2. Prerequisite check and auto-install

```
python --version
dnsx -version
```

For anything that fails, run the Auto-install commands from Prerequisites in the order given, then re-run the version check. Record the working dnsx path as `<dnsx>`.

Ledger: one entry for `--step "2 python" --tool python` and one for `--step "2 dnsx" --tool dnsx`; status `done`, `done-after-install` (with `--install "<cmd> -> ok"`) or `not-performed` (with `--reason` and `--install "<every cmd tried> -> <result>"`). On not-performed send the NOT PERFORMED line and continue.

### 3. Create the output folder

bash: `mkdir -p <outdir>`  PowerShell: `New-Item -ItemType Directory -Force "<outdir>" | Out-Null`

Ledger: `--step "3 outdir" --tool mkdir --status done --outputs <outdir>`.

### 4. Wordlist

When a `<wordlist>` path was given and the file exists and is non-empty, use it. Otherwise (none given, or the given file is missing or empty) download the SecLists 20K list without asking and use `<outdir>/wordlist.txt` as `<wordlist>` from here on (binary download, so no BOM is added):

```
python -c "import sys,urllib.request;urllib.request.urlretrieve(sys.argv[1],sys.argv[2])" https://raw.githubusercontent.com/danielmiessler/SecLists/master/Discovery/DNS/subdomains-top1million-20000.txt <outdir>/wordlist.txt
```

Fallback when the Python download fails: `curl -sL --fail <url> -o <outdir>/wordlist.txt` (PowerShell: `curl.exe`, or `Invoke-WebRequest -Uri <url> -OutFile <outdir>/wordlist.txt`).

Ledger: `--step "4 wordlist" --tool seclists-download` (or `--tool user-wordlist`) `--status done --outputs <wordlist> --count <entries>`; put the source (user path, or the raw GitHub URL) in `--reason`. A given path that did not exist is noted in the same reason. When every download attempt fails: `not-performed`, reason with the error, NOT PERFORMED line, continue (steps 8-9 then log not-performed with reason "no wordlist").

### 5. Resolvers

Primary source:

```
python -c "import sys,urllib.request;urllib.request.urlretrieve(sys.argv[1],sys.argv[2])" https://raw.githubusercontent.com/trickest/resolvers/main/resolvers.txt <outdir>/resolvers.txt
```

Fallback 1, when the primary download fails or the file is empty: same command with `https://raw.githubusercontent.com/trickest/resolvers/main/resolvers-trusted.txt`.

Fallback 2, when both downloads fail (offline, blocked): write the public resolver list:

```
python -c "import sys;open(sys.argv[1],'w',encoding='ascii',newline='\n').write('1.1.1.1\n8.8.8.8\n9.9.9.9\n')" <outdir>/resolvers.txt
```

Ledger, three entries: `--step "5 resolvers trickest" --tool trickest-resolvers`, `--step "5 resolvers trusted fallback" --tool trickest-resolvers-trusted`, `--step "5 resolvers public fallback" --tool public-resolvers`. The source that produced the file is `done` with `--outputs <outdir>/resolvers.txt --count <n>`; a source that was tried and failed is `failed` with the error; a fallback that was not needed is `not-performed` with reason "earlier source succeeded". When the public fallback was used, also tell the user in one line that the run uses 3 public resolvers.

### 6. Count inputs

```
python -c "import sys;[print(f, sum(1 for l in open(f,encoding='utf-8',errors='ignore') if l.strip())) for f in sys.argv[1:]]" <wordlist> <outdir>/resolvers.txt
```

Ledger: `--step "6 count inputs" --tool python --status done --outputs <wordlist> <outdir>/resolvers.txt --count <wordlist_count>`.

### 7. Wildcard check

Generate three random labels that cannot exist and resolve them:

```
python -c "import sys,secrets;open(sys.argv[2],'w',encoding='ascii',newline='\n').write(''.join(secrets.token_hex(8)+'.'+sys.argv[1]+'\n' for _ in range(3)))" <target> <outdir>/wildcard-probes.txt
<dnsx> -l <outdir>/wildcard-probes.txt -r <outdir>/resolvers.txt -a -resp -nc -silent -retry 2 -o <outdir>/wildcard-check.txt
```

- `wildcard-check.txt` missing or empty: no wildcard DNS at the apex level.
- Any probe resolved: the zone has wildcard DNS, so every candidate will "resolve". The IPs in `wildcard-check.txt` are the wildcard IPs; step 9 removes them.

Ledger: `--step "7 wildcard check" --tool dnsx --status done --outputs <outdir>/wildcard-probes.txt --count <probes that resolved>` and put `wildcard=yes <ips>` or `wildcard=no` in `--reason`. dnsx unavailable: `not-performed`, reason "dnsx unavailable".

### 8. Run the brute force

Primary form. dnsx builds `<word>.<target>` candidates itself from `-d` and `-w`:

```
<dnsx> -d <target> -w <wordlist> -r <outdir>/resolvers.txt -a -resp -nc -silent -t 100 -retry 2 -o <outdir>/<target>-brute-raw.txt
```

Flags:
- `-d` - target domain to brute force
- `-w` - wordlist of subdomain labels
- `-r` - resolver file
- `-a` - query A records (a host is kept only if it resolves)
- `-resp` - record the resolved IPs (lines look like `host [A] [ip]`; step 9 needs them and strips them)
- `-nc` - no colour codes in the output
- `-silent` - print only results
- `-t` - concurrent threads (use 25 with the 3-resolver public fallback list)
- `-retry` - retries per failed query
- `-o` - output file

Fallback form (list mode), used when the primary command exits non-zero or rejects `-d`/`-w`: pre-build the candidates and resolve them with `-l`:

```
python -c "import sys;t=sys.argv[2];w=[l.strip() for l in open(sys.argv[1],encoding='utf-8-sig',errors='ignore') if l.strip()];open(sys.argv[3],'w',encoding='utf-8',newline='\n').write(''.join(x+'.'+t+'\n' for x in w))" <wordlist> <target> <outdir>/brute-targets.txt
<dnsx> -l <outdir>/brute-targets.txt -r <outdir>/resolvers.txt -a -resp -nc -silent -t 100 -retry 2 -o <outdir>/<target>-brute-raw.txt
```

dnsx may not create the output file when nothing resolved; that is a result of 0, not a failure (create the empty file so the ledger entry has an output: `python -c "import sys;open(sys.argv[1],'a').close()" <outdir>/<target>-brute-raw.txt`).

Ledger, two entries: `--step "8 dnsx brute -d/-w" --tool dnsx` and `--step "8 dnsx brute list-mode fallback" --tool dnsx`. The form that produced the result is `done` with `--outputs <outdir>/<target>-brute-raw.txt --count <lines>`; a form that errored is `failed` with the error text; the fallback when the primary worked is `not-performed` with reason "primary -d/-w form succeeded". dnsx unavailable or no wordlist: both entries `not-performed` with that reason.

### 9. Wildcard filtering

(a) IP filter, always run (with no wildcard IPs it removes nothing and just writes the clean hostname list):

```
python <skill-dir>/scripts/wildcard_filter.py --raw <outdir>/<target>-brute-raw.txt --wildcard-check <outdir>/wildcard-check.txt --out <outdir>/<target>-brute.txt
```

It drops every host whose A records are all wildcard IPs, strips the IPs, de-duplicates, and prints a JSON summary (`wildcard`, `wildcard_ips`, `raw_hosts`, `kept`, `removed`).

(b) dnsx wildcard pass, run when step 7 found wildcard DNS or step 10 flags the count (it catches wildcards on deeper levels and wildcards that rotate IPs):

```
python -c "import sys,shutil;shutil.copyfile(sys.argv[1],sys.argv[2])" <outdir>/<target>-brute.txt <outdir>/<target>-brute-ipfiltered.txt
<dnsx> -l <outdir>/<target>-brute-ipfiltered.txt -wd <target> -r <outdir>/resolvers.txt -a -silent -t 100 -retry 2 -o <outdir>/<target>-brute-wd.txt
```

When the command exits 0, its output replaces the final list (an absent output file means 0 hosts survived; write an empty `<target>-brute.txt`):

```
python -c "import sys,shutil,os;s,d=sys.argv[1:3];shutil.copyfile(s,d) if os.path.exists(s) else open(d,'w').close()" <outdir>/<target>-brute-wd.txt <outdir>/<target>-brute.txt
```

When it errors, keep the result of (a) as `<target>-brute.txt`.

Ledger, two entries: `--step "9 wildcard filter ip" --tool wildcard_filter.py --status done --outputs <outdir>/<target>-brute.txt --count <kept>` with `removed=<n>` in `--reason`; and `--step "9 wildcard filter dnsx -wd" --tool dnsx` as `done` (`--outputs <outdir>/<target>-brute.txt --count <kept>`), `failed` (error text), or `not-performed` with reason "target has no wildcard DNS" (or "dnsx unavailable"). When step 8 was not performed, (a) is `not-performed` with reason "no brute-force output".

### 10. Count and check results

```
python -c "import sys,os;p=sys.argv[1];print(sum(1 for l in open(p,encoding='utf-8',errors='ignore') if l.strip()) if os.path.exists(p) else 0)" <outdir>/<target>-brute.txt
```

- 0 found with the public fallback resolvers or many resolver errors in step 8: report zero found and name the resolver source in the report.
- Count above half of the wordlist size while step 7 said no wildcard: unfiltered wildcard DNS. Run step 9 (b) now, log it under step 9, and count again.

Ledger: `--step "10 count results" --tool python --status done --outputs <outdir>/<target>-brute.txt --count <count>`.

### 11. Final report and hand-off

Print the report below (Performed / Not performed rows come from `recon/<project>/run-ledger.jsonl`, entries for this skill and target) and hand `<outdir>/<target>-brute.txt` to the next recon step (subdomain-orchestrator merges it with the passive results).

Ledger: `--step "11 final report" --tool agent --status done --outputs <outdir>/<target>-brute.txt --count <count>`.

### 12. Ledger check

Read `recon/<project>/run-ledger.jsonl` and confirm there is an entry for each of: 1 inputs, 2 python, 2 dnsx, 3 outdir, 4 wordlist, 5 resolvers trickest, 5 resolvers trusted fallback, 5 resolvers public fallback, 6 count inputs, 7 wildcard check, 8 dnsx brute -d/-w, 8 dnsx brute list-mode fallback, 9 wildcard filter ip, 9 wildcard filter dnsx -wd, 10 count results, 11 final report. Add any missing entry with its true status, then write `--step "12 ledger check" --tool ledger.py --status done --outputs recon/<project>/run-ledger.jsonl --count <entries for this target>`. List every `failed` / `not-performed` entry to the user with its reason.

## Output

- `<outdir>/<target>-brute.txt` - subdomains resolved by brute force after wildcard filtering, one hostname per line
- `<outdir>/<target>-brute-raw.txt` - raw dnsx output with resolved IPs
- `<outdir>/<target>-brute-ipfiltered.txt`, `<outdir>/<target>-brute-wd.txt` - intermediate lists of the dnsx wildcard pass (wildcard zones only)
- `<outdir>/wildcard-probes.txt`, `<outdir>/wildcard-check.txt` - wildcard probe names and their answers
- `<outdir>/resolvers.txt` - resolver list used for the run
- `<outdir>/wordlist.txt` - downloaded SecLists wordlist (when no wordlist was given)
- `<outdir>/brute-targets.txt` - candidate hostnames (only when the list-mode fallback ran)
- `recon/<project>/run-ledger.jsonl`, `recon/<project>/RUN-LOG.md` - run ledger

## Final Report Format

```
=== Brute Force Complete ===
Target: <target>
Wordlist: <wordlist> (<wordlist_count> entries, source: <user path | SecLists top-20000 download>)
Resolvers: <resolver_count> (source: <trickest | trickest-trusted | public fallback>)
Wildcard DNS: <yes (ips) / no>
Raw resolved: <raw_count>   Removed as wildcard: <removed>
Found: <count> subdomains

Output: <outdir>/<target>-brute.txt

Performed / Not performed
| Step | Tool / technique | Status | Count | Reason / install attempt |
|---|---|---|---|---|
| 1 inputs | agent | done | | |
| 2 python | python | ... | | |
| 2 dnsx | dnsx | ... | | |
| 3 outdir | mkdir | ... | | |
| 4 wordlist | user-wordlist / seclists-download | ... | | |
| 5 resolvers trickest | trickest-resolvers | ... | | |
| 5 resolvers trusted fallback | trickest-resolvers-trusted | ... | | |
| 5 resolvers public fallback | public-resolvers | ... | | |
| 6 count inputs | python | ... | | |
| 7 wildcard check | dnsx | ... | | |
| 8 dnsx brute -d/-w | dnsx | ... | | |
| 8 dnsx brute list-mode fallback | dnsx | ... | | |
| 9 wildcard filter ip | wildcard_filter.py | ... | | |
| 9 wildcard filter dnsx -wd | dnsx | ... | | |
| 10 count results | python | ... | | |
| 11 final report | agent | ... | | |
| 12 ledger check | ledger.py | ... | | |
```

Every row is filled from the ledger with its real status (`done`, `done-after-install`, `failed`, `not-performed`) and reason.

## Wordlists

The default when no wordlist is given is always SecLists `Discovery/DNS/subdomains-top1million-20000.txt` (20K entries), raw URL:
https://raw.githubusercontent.com/danielmiessler/SecLists/master/Discovery/DNS/subdomains-top1million-20000.txt

A wordlist the user passes is used exactly as given, whatever its size (for example SecLists `subdomains-top1million-110000.txt`, or jhaddix `all.txt`, https://gist.github.com/jhaddix/86a06c5dc309d08580a018c66354a056).

## Performance Notes

Rough timings at `-t 100` with a good resolver list:
- 20K wordlist: about 10-20 minutes
- 110K wordlist: about 30-60 minutes
- 2M wordlist: several hours

Speed depends on network bandwidth, thread count and resolver quality. Lower `-t` to 25-50 on weak connections or home routers.

## Error Handling

Every case below is logged in the ledger, reported to the user in one NOT PERFORMED line when a step could not run, and the run continues.

- dnsx missing: auto-install (Prerequisites), re-check, retry; when all routes fail, steps 7, 8, 9b are `not-performed` with reason "dnsx unavailable".
- No wordlist given, or the given path does not exist: download the SecLists 20K list to `<outdir>/wordlist.txt` (step 4).
- Resolver download failed: `resolvers-trusted.txt`, then the public resolvers; the source used is logged.
- dnsx rejects `-d`/`-w` or exits non-zero: list-mode fallback (step 8).
- Huge result count: wildcard DNS; step 9 (b) runs (step 10 triggers it).
- dnsx does not depend on massdns (unlike puredns), so nothing else needs installing.
