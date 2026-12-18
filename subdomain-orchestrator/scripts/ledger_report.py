#!/usr/bin/env python3
"""Print the "Performed / Not performed" table for one target from the run ledger.

Reads recon/<project>/run-ledger.jsonl (written by scripts/ledger.py) and prints one
Markdown table row per ledger entry of the given skills for the given target.

Usage:
    python scripts/ledger_report.py --project-dir recon/<project> --target <apex>
    python scripts/ledger_report.py --project-dir recon/<project> --target <apex> --all
    python scripts/ledger_report.py --project-dir recon/<project> --target <apex> --append <report-file>

By default only the latest entry per (skill, step, tool) is shown, so a re-run of a
step replaces its older entry; --all shows every entry. Default skills: the
orchestrator and its four phase skills. Exit code is always 0 when the ledger was
read; a missing ledger prints a table with a single "no ledger" row and exits 1.
Python 3 stdlib only; no network access.
"""
import argparse
import json
import os
import sys

DEFAULT_SKILLS = ["subdomain-orchestrator", "subdomain-passive", "subdomain-brute",
                  "subdomain-permutations", "subdomain-prober"]
PERFORMED = ("done", "done-after-install")


def cell(value):
    return str(value).replace("|", "/").replace("\r", " ").replace("\n", " ").strip() or "-"


def load(path, target, skills):
    entries = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            if skills and e.get("skill") not in skills:
                continue
            if target and (e.get("target") or "").strip().lower().rstrip(".") != target:
                continue
            entries.append(e)
    return entries


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project-dir", required=True, help="recon/<project> folder holding run-ledger.jsonl")
    ap.add_argument("--target", required=True, help="apex the report is about (ledger --target value)")
    ap.add_argument("--skills", nargs="*", default=DEFAULT_SKILLS,
                    help="skills to include (default: orchestrator + the four phase skills)")
    ap.add_argument("--all", action="store_true", help="show every entry, not only the latest per skill/step/tool")
    ap.add_argument("--append", help="also append the table to this file (UTF-8, no BOM, LF)")
    args = ap.parse_args()

    target = args.target.strip().lower().rstrip(".")
    ledger = os.path.join(args.project_dir, "run-ledger.jsonl")
    lines = ["Performed / Not performed (from run-ledger.jsonl, target " + target + "):",
             "| Skill | Step | Tool / technique | Status | Count | Reason | Install attempt |",
             "|---|---|---|---|---|---|---|"]
    rc = 0
    if not os.path.isfile(ledger):
        lines.append("| - | - | - | not-performed | - | no ledger at " + cell(ledger.replace("\\", "/")) + " | - |")
        entries = []
        rc = 1
    else:
        entries = load(ledger, target, set(args.skills))
        if not args.all:
            latest = {}
            for e in entries:  # later entries overwrite earlier ones, first-seen order is kept
                latest[(e.get("skill"), e.get("step"), e.get("tool"))] = e
            entries = list(latest.values())
        order = {s: i for i, s in enumerate(args.skills)}
        entries.sort(key=lambda e: order.get(e.get("skill"), len(order)))  # stable: ledger order within a skill
        for e in entries:
            count = e.get("count")
            lines.append("| " + " | ".join([
                cell(e.get("skill", "")), cell(e.get("step", "")), cell(e.get("tool", "")),
                cell(e.get("status", "")), cell("" if count is None else count),
                cell(e.get("reason", "")), cell(e.get("install_attempt", "")),
            ]) + " |")
        seen = {e.get("skill") for e in entries}
        for s in args.skills:
            if s not in seen:
                lines.append("| " + cell(s) + " | - | - | not-performed | - | no ledger entry for this skill and target | - |")

    performed = sum(1 for e in entries if e.get("status") in PERFORMED)
    failed = sum(1 for e in entries if e.get("status") == "failed")
    notperf = sum(1 for e in entries if e.get("status") == "not-performed")
    lines.append("")
    lines.append(f"Totals: {performed} performed, {failed} failed, {notperf} not-performed, {len(entries)} entries")

    text = "\n".join(lines) + "\n"
    sys.stdout.write(text)
    if args.append:
        os.makedirs(os.path.dirname(os.path.abspath(args.append)), exist_ok=True)
        with open(args.append, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n" + text)
    return rc


if __name__ == "__main__":
    sys.exit(main())
