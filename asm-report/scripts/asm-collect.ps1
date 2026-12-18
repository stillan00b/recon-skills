<#
  asm-collect.ps1 - fast, passive-only external attack-surface collection for the
  ARCANUM ASM report (Windows PowerShell 5.1+ / PowerShell 7). Portable sibling:
  asm_collect.py (Python 3 stdlib, any OS) - same pipeline, same outputs.

  Pipeline:  subfinder (passive) + crt.sh  ->  dnsx (resolve)  ->  httpx (probe)
  Output:    <OutDir>\subs.txt, resolved.txt, httpx.jsonl  (one JSON object per probed URL)
             <OutDir>\collect-status.json (status, count and reason per source/tool:
             subfinder-provider-keys, subfinder, crt.sh, dnsx, httpx) - copy every entry
             into the run ledger.
  No brute force, permutation, ffuf, nuclei or screenshots.

  Every source runs on every call. A source that is missing or fails is recorded in
  collect-status.json and the pipeline continues with what it has (no dnsx -> httpx probes
  subs.txt directly). The script always writes all four files.

  Usage (from the skill folder):
    powershell -ExecutionPolicy Bypass -File scripts/asm-collect.ps1 -Domain <apex> -OutDir recon/<project>/asm/<apex>
    # (macOS/Linux with PowerShell 7: pwsh -File ... ; or simply use asm_collect.py)
    # parameters: -BinDir <dir with subfinder/dnsx/httpx>  -HttpxPath <path to ProjectDiscovery httpx>
    #             -Resolvers "1.1.1.1,8.8.8.8,9.9.9.9"  -Timeout 8

  Tools are found in -BinDir, then $env:PD_BIN_DIR, then PATH, then $HOME\go\bin.
  httpx name clash: the Python package `httpx` also installs an `httpx` command. If that
  one wins on PATH the probe step breaks. Set -HttpxPath or $env:HTTPX_BIN to the
  ProjectDiscovery binary (usually in $HOME\go\bin) if the auto-detection picks wrong.
#>
param(
  [Parameter(Mandatory=$true)][string]$Domain,
  [Parameter(Mandatory=$true)][string]$OutDir,
  [int]$Timeout = 8,
  [string]$BinDir = $env:PD_BIN_DIR,
  [string]$HttpxPath = $env:HTTPX_BIN,
  [string]$Resolvers = "1.1.1.1,8.8.8.8,9.9.9.9"
)

$ErrorActionPreference = "Stop"

# Returns the tool path, or $null when it cannot be found (recorded in collect-status.json).
function Resolve-Tool([string]$name, [string]$explicit) {
  if ($explicit) {
    if (Test-Path -LiteralPath $explicit) { return (Resolve-Path -LiteralPath $explicit).Path }
    Write-Host "    (warning: $name not found at '$explicit'; searching bin dir and PATH)"
  }
  if ($BinDir) {
    foreach ($cand in @("$name.exe", $name)) {
      $p = Join-Path $BinDir $cand
      if (Test-Path -LiteralPath $p) { return $p }
    }
  }
  $hits = @(Get-Command $name -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
  if ($name -eq "httpx") {
    # Skip the Python httpx CLI (lives in a Python Scripts/bin or pipx dir).
    # The Python shim is also tiny; ProjectDiscovery httpx is a Go binary of tens of MB.
    $hits = @($hits | Where-Object { $_ -notmatch '(?i)python|pipx|site-packages|[\\/]Scripts[\\/]' } |
      Where-Object { (Get-Item -LiteralPath $_).Length -ge 1MB })
  }
  if ($hits.Count -gt 0) { return $hits[0] }
  foreach ($cand in @("$name.exe", $name)) {
    $goBin = Join-Path (Join-Path (Join-Path $HOME "go") "bin") $cand
    if (Test-Path -LiteralPath $goBin) { return $goBin }
  }
  return $null
}

function Get-MissingReason([string]$name) {
  return "$name not found in -BinDir, PD_BIN_DIR, PATH or ~/go/bin (install: python scripts/pd_install.py $name)"
}

function New-Entry([string]$status, $count, [string]$reason, [string[]]$outputs) {
  return [ordered]@{ status = $status; count = $count; reason = $reason; outputs = @($outputs | Where-Object { $_ }) }
}

# Runs a native tool with an empty stdin ($null piped in = immediate EOF, so the tool cannot
# hang under a non-interactive runner). Returns @{ lines = ...; err = ... }.
function Invoke-Tool([string]$exe, [string[]]$toolArgs) {
  $lines = @(); $err = ""
  try {
    $raw = $null | & $exe @toolArgs
    $lines = @($raw | ForEach-Object { "$_".Trim().Trim([char]0xFEFF) } | Where-Object { $_ })
    if ($LASTEXITCODE -ne 0) { $err = "$([IO.Path]::GetFileName($exe)) exited $LASTEXITCODE" }
  } catch {
    $err = "could not run $([IO.Path]::GetFileName($exe)): $($_.Exception.Message)"
  }
  if ($err) { Write-Host "    (warning: $err)" }
  return @{ lines = $lines; err = $err }
}

$subfinder = Resolve-Tool "subfinder" $null
$dnsx      = Resolve-Tool "dnsx" $null
$httpx     = Resolve-Tool "httpx" $HttpxPath
Write-Host "[*] tools: $subfinder | $dnsx | $httpx"

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$subsFile     = Join-Path $OutDir "subs.txt"
$resolvedFile = Join-Path $OutDir "resolved.txt"
$httpxFile    = Join-Path $OutDir "httpx.jsonl"
$statusFile   = Join-Path $OutDir "collect-status.json"
$noBom        = New-Object System.Text.UTF8Encoding($false)
$st           = [ordered]@{}

# subfinder provider API keys (values are never printed)
$cfgCands = @((Join-Path $HOME ".config/subfinder/provider-config.yaml"),
              (Join-Path $HOME "Library/Application Support/subfinder/provider-config.yaml"))
if ($env:APPDATA) { $cfgCands += (Join-Path $env:APPDATA "subfinder/provider-config.yaml") }
$cfg = $cfgCands | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
$nKeys = 0
if ($cfg) { $nKeys = @(Get-Content -LiteralPath $cfg | Where-Object { $_ -match '^\s*-\s*\S' }).Count }
if ($nKeys -gt 0) {
  $st["subfinder-provider-keys"] = New-Entry "done" $nKeys "" @($cfg)
} else {
  $cfgShown = if ($cfg) { $cfg } else { '$HOME/.config/subfinder/provider-config.yaml' }
  $st["subfinder-provider-keys"] = New-Entry "not-performed" 0 "no API keys in subfinder provider-config.yaml: keyed passive sources were not queried (add keys under each source name in $cfgShown)" @()
}

Write-Host "[*] 1/3 Passive subdomain enumeration (subfinder + crt.sh) for $Domain"
$Domain = $Domain.Trim().ToLower().TrimEnd('.')
$names = New-Object System.Collections.Generic.List[string]
if ($subfinder) {
  $r = Invoke-Tool $subfinder @("-d", $Domain, "-all", "-silent")
  foreach ($n in $r.lines) { $names.Add([string]$n) }
  if ($r.err -and $r.lines.Count -eq 0) { $st["subfinder"] = New-Entry "failed" 0 $r.err @() }
  else { $st["subfinder"] = New-Entry "done" $r.lines.Count $r.err @($subsFile) }
} else {
  $st["subfinder"] = New-Entry "not-performed" $null (Get-MissingReason "subfinder") @()
}

# crt.sh certificate transparency; often slow or 5xx, so retry before recording a failure
$crtNames = $null; $crtErr = ""
for ($i = 1; $i -le 3 -and $null -eq $crtNames; $i++) {
  try {
    $crt = Invoke-RestMethod -Uri "https://crt.sh/?q=%25.$Domain&output=json" -TimeoutSec 30
    $crtNames = @($crt | ForEach-Object { $_.name_value -split "`n" } |
      ForEach-Object { $_.Trim().ToLower() -replace '^\*\.', '' } |
      Where-Object { $_ -like "*.$Domain" -or $_ -eq $Domain })
  } catch {
    $crtErr = $_.Exception.Message
    if ($i -lt 3) { Start-Sleep -Seconds (5 * $i) }
  }
}
if ($null -ne $crtNames) {
  foreach ($n in $crtNames) { $names.Add([string]$n) }
  $st["crt.sh"] = New-Entry "done" $crtNames.Count "" @($subsFile)
} else {
  $st["crt.sh"] = New-Entry "failed" 0 "crt.sh query failed after 3 attempts: $crtErr" @()
  Write-Host "    (crt.sh failed: $crtErr)"
}
$names.Add($Domain)   # always include the apex itself

# Dedupe, strip BOM/whitespace, write BOM-free (a BOM leaks into dnsx/httpx as a bogus hostname).
$uniq = @($names | ForEach-Object { $_.Trim().Trim([char]0xFEFF).ToLower() } | Where-Object { $_ } | Sort-Object -Unique)
[IO.File]::WriteAllLines($subsFile, [string[]]$uniq, $noBom)
Write-Host "    -> $($uniq.Count) unique candidate names"

Write-Host "[*] 2/3 Resolving (dnsx)"
$resolved = @(); $probeInput = $subsFile
if ($dnsx) {
  $r = Invoke-Tool $dnsx @("-l", $subsFile, "-silent", "-r", $Resolvers, "-retry", "2")
  $resolved = @($r.lines)
  if ($r.err -and $resolved.Count -eq 0) {
    $st["dnsx"] = New-Entry "failed" 0 "$($r.err); httpx probes subs.txt directly" @()
  } else {
    $st["dnsx"] = New-Entry "done" $resolved.Count $r.err @($resolvedFile)
    $probeInput = $resolvedFile
  }
} else {
  $st["dnsx"] = New-Entry "not-performed" $null "$(Get-MissingReason 'dnsx'); httpx probes subs.txt directly" @()
}
[IO.File]::WriteAllLines($resolvedFile, [string[]]$resolved, $noBom)
Write-Host "    -> $($resolved.Count) resolve"

Write-Host "[*] 3/3 Probing live hosts (httpx: status, title, tech, IP, CNAME, server, TLS)"
$lines = @()
if (-not $httpx) {
  $st["httpx"] = New-Entry "not-performed" $null (Get-MissingReason "httpx") @()
} elseif ($probeInput -eq $resolvedFile -and $resolved.Count -eq 0) {
  $st["httpx"] = New-Entry "not-performed" 0 "dnsx resolved 0 names: nothing to probe" @()
} else {
  $r = Invoke-Tool $httpx @("-l", $probeInput, "-json", "-silent",
    "-status-code", "-title", "-tech-detect", "-ip", "-cname", "-web-server", "-tls-grab",
    "-follow-redirects", "-timeout", "$Timeout", "-rate-limit", "150")
  $lines = @($r.lines | Where-Object { $_.StartsWith("{") })
  if ($r.err -and $lines.Count -eq 0) { $st["httpx"] = New-Entry "failed" 0 $r.err @() }
  else { $st["httpx"] = New-Entry "done" $lines.Count $r.err @($httpxFile) }
}
[IO.File]::WriteAllLines($httpxFile, [string[]]$lines, $noBom)
Write-Host "    -> $($lines.Count) httpx rows (dedupe by hostname before quoting a live-host count)"

$statusJson = ([ordered]@{ domain = $Domain; sources = $st }) | ConvertTo-Json -Depth 6
[IO.File]::WriteAllText($statusFile, $statusJson + "`n", $noBom)

Write-Host ""
Write-Host "DONE. Artifacts:"
Write-Host "  subs:     $subsFile"
Write-Host "  resolved: $resolvedFile"
Write-Host "  httpx:    $httpxFile   (feed this to the ASM report)"
Write-Host "  status:   $statusFile   (one ledger entry per source below)"
foreach ($k in $st.Keys) {
  $e = $st[$k]
  $line = "  {0,-24} {1}" -f $k, $e.status
  if ($null -ne $e.count) { $line += "  count=$($e.count)" }
  if ($e.reason) { $line += "  reason: $($e.reason)" }
  Write-Host $line
}
exit 0
