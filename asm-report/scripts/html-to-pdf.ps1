<#
  html-to-pdf.ps1 - render the self-contained ARCANUM ASM report HTML to PDF via headless
  Chromium (Edge or Chrome). Honors the template's @media print CSS. Windows only;
  portable sibling: html_to_pdf.py (Linux/macOS/Windows).

  Usage:
    powershell -ExecutionPolicy Bypass -File scripts/html-to-pdf.ps1 -Html <outdir>/asm-<target>-<date>.html [-Pdf <path.pdf>] [-Browser <path to chrome/msedge>]
  On macOS/Linux use html_to_pdf.py; with PowerShell 7 there it is `pwsh -File ...` plus -Browser.

  If -Pdf is omitted the PDF is written next to the HTML (same name, .pdf).
  Browser: -Browser, then $env:CHROME_PATH, then the standard Edge/Chrome install paths.
#>
param(
  [Parameter(Mandatory=$true)][string]$Html,
  [string]$Pdf,
  [string]$Browser = $env:CHROME_PATH
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Html)) { throw "HTML not found: $Html" }
$Html = (Resolve-Path -LiteralPath $Html).Path
if (-not $Pdf) { $Pdf = [IO.Path]::ChangeExtension($Html, ".pdf") }
$Pdf = [IO.Path]::GetFullPath($Pdf)

# Locate a headless-capable Chromium browser
$candidates = @(
  $Browser,
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
  "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { $_ }
$exe = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $exe) { throw "No Edge/Chrome found for headless PDF rendering. Pass -Browser or set CHROME_PATH." }

$uri = ([Uri]$Html).AbsoluteUri

# Remove any stale output so we can detect a fresh render
if (Test-Path -LiteralPath $Pdf) { Remove-Item -LiteralPath $Pdf -Force }

$browserArgs = @(
  "--headless=new",
  "--disable-gpu",
  "--no-pdf-header-footer",
  "--print-to-pdf=`"$Pdf`"",
  "`"$uri`""
)

# Start-Process avoids PS 5.1 wrapping the browser's stderr (it logs the byte
# count to stderr) as a fatal NativeCommandError.
Start-Process -FilePath $exe -ArgumentList $browserArgs -NoNewWindow -Wait

# headless=new sometimes needs a moment to flush the file
$tries = 0
while (-not (Test-Path -LiteralPath $Pdf) -and $tries -lt 20) { Start-Sleep -Milliseconds 150; $tries++ }

if (Test-Path -LiteralPath $Pdf) {
  $kb = [math]::Round((Get-Item -LiteralPath $Pdf).Length/1KB,1)
  Write-Host "PDF written: $Pdf ($kb KB) via $([IO.Path]::GetFileName($exe))"
} else {
  throw "PDF rendering failed (no output produced by $exe)."
}
