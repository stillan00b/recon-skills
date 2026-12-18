#!/usr/bin/env python3
"""html_to_pdf.py - render the self-contained ARCANUM ASM report HTML to PDF via headless
Chromium (Chrome, Chromium, Edge or Brave). Honors the template's @media print CSS.
Python 3 stdlib only; Linux, macOS and Windows. (Windows PowerShell sibling: html-to-pdf.ps1.)

Usage (from the skill folder):
    python3 scripts/html_to_pdf.py <outdir>/asm-<target>-<date>.html [-o out.pdf] [--browser PATH]

Browser lookup: --browser, then $CHROME_PATH, then common names on PATH, then the
standard install locations for the current OS.
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import time

PATH_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
              "microsoft-edge", "microsoft-edge-stable", "brave-browser", "chrome", "msedge"]


def os_locations():
    if sys.platform == "darwin":
        return [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        ]
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        lad = os.environ.get("LOCALAPPDATA", "")
        return [
            os.path.join(pf, r"Microsoft\Edge\Application\msedge.exe"),
            os.path.join(pf86, r"Microsoft\Edge\Application\msedge.exe"),
            os.path.join(pf, r"Google\Chrome\Application\chrome.exe"),
            os.path.join(pf86, r"Google\Chrome\Application\chrome.exe"),
            os.path.join(lad, r"Google\Chrome\Application\chrome.exe") if lad else "",
        ]
    return ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
            "/snap/bin/chromium", "/usr/bin/microsoft-edge"]


def find_browser(explicit):
    for cand in [explicit, os.environ.get("CHROME_PATH")]:
        if cand and os.path.isfile(cand):
            return cand
    for name in PATH_NAMES:
        p = shutil.which(name)
        if p:
            return p
    for p in os_locations():
        if p and os.path.isfile(p):
            return p
    sys.exit("[!] No Chrome/Chromium/Edge found. Install one or pass --browser / set CHROME_PATH.")


def main():
    ap = argparse.ArgumentParser(description="HTML -> PDF via headless Chromium")
    ap.add_argument("html", help="path to the report HTML")
    ap.add_argument("-o", "--pdf", help="output PDF (default: next to the HTML)")
    ap.add_argument("--browser", help="path to a Chromium-based browser binary")
    a = ap.parse_args()

    html = pathlib.Path(a.html).resolve()
    if not html.is_file():
        sys.exit(f"[!] HTML not found: {html}")
    pdf = pathlib.Path(a.pdf).resolve() if a.pdf else html.with_suffix(".pdf")
    browser = find_browser(a.browser)

    if pdf.exists():
        pdf.unlink()  # stale output would mask a failed render
    cmd = [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
           f"--print-to-pdf={pdf}", html.as_uri()]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        cmd.insert(1, "--no-sandbox")  # Chromium refuses to run as root without it
    subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=120)

    for _ in range(20):  # headless=new sometimes needs a moment to flush
        if pdf.exists():
            break
        time.sleep(0.15)
    if not pdf.exists():
        sys.exit(f"[!] PDF rendering failed (no output produced by {browser}).")
    print(f"PDF written: {pdf} ({pdf.stat().st_size / 1024:.1f} KB) via {os.path.basename(browser)}")


if __name__ == "__main__":
    main()
