#!/usr/bin/env python3
"""Append one entry to the recon run ledger (Python 3 stdlib only, any OS).

Every skill in this package records every checklist step, tool and technique it ran,
or could not run, so a separate auditor can check the run afterwards.

Writes two files under the project folder (created if missing):
  run-ledger.jsonl  one JSON object per line (machine-readable, read by the auditor)
  RUN-LOG.md        one human-readable line per entry

Status values:
  done                the step ran and produced its outputs
  done-after-install  a tool was missing, was installed, and the step then ran
  failed              the step ran but errored or produced nothing usable
  not-performed       the step could not run (tool missing and install failed,
                      API key not set, no in-scope input, ...)

For failed / not-performed entries a warning is printed to stderr; the agent must also
tell the user in chat, then CONTINUE with the next step (never stop the run).

Example:
  python3 scripts/ledger.py --project-dir recon/acme --skill subdomain-passive \
      --target acme.com --step "4 subfinder" --tool subfinder --status done \
      --outputs recon/acme/subs/acme.com/acme.com-subfinder.txt --count 412
"""
import argparse
import datetime
import json
import os
import sys

STATUSES = ("done", "done-after-install", "failed", "not-performed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project-dir", required=True, help="recon/<project> folder")
    ap.add_argument("--skill", required=True, help="skill folder name, e.g. subdomain-passive")
    ap.add_argument("--step", required=True, help='checklist step, e.g. "4 subfinder"')
    ap.add_argument("--status", required=True, choices=STATUSES)
    ap.add_argument("--target", default="", help="apex, org name or other input this entry is about")
    ap.add_argument("--technique", default="", help="technique name if different from the step")
    ap.add_argument("--tool", default="-", help="binary, script or service used")
    ap.add_argument("--reason", default="", help="why it failed / was not performed (required for those)")
    ap.add_argument("--install", default="", help="install attempt: command tried and its result")
    ap.add_argument("--outputs", nargs="*", default=[], help="output files written")
    ap.add_argument("--count", type=int, default=None, help="number of results, if meaningful")
    a = ap.parse_args()

    if a.status in ("failed", "not-performed") and not a.reason:
        ap.error("--reason is required for status failed / not-performed")

    os.makedirs(a.project_dir, exist_ok=True)
    entry = {
        "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skill": a.skill,
        "target": a.target,
        "step": a.step,
        "technique": a.technique or a.step,
        "tool": a.tool,
        "status": a.status,
        "reason": a.reason,
        "install_attempt": a.install,
        "outputs": [p.replace("\\", "/") for p in a.outputs],
        "count": a.count,
    }
    with open(os.path.join(a.project_dir, "run-ledger.jsonl"), "a", encoding="ascii", errors="replace", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=True) + "\n")

    mark = {"done": "OK  ", "done-after-install": "OK+I", "failed": "FAIL", "not-performed": "SKIP"}[a.status]
    line = f"- {entry['ts']} [{mark}] {a.skill} | {a.target or '-'} | {a.step} | {a.tool}"
    if a.count is not None:
        line += f" | count={a.count}"
    if a.reason:
        line += f" | reason: {a.reason}"
    if a.install:
        line += f" | install: {a.install}"
    with open(os.path.join(a.project_dir, "RUN-LOG.md"), "a", encoding="ascii", errors="replace", newline="\n") as fh:
        fh.write(line + "\n")

    if a.status in ("failed", "not-performed"):
        print(f"[LEDGER WARNING] {a.skill} step '{a.step}' {a.status.upper()}: {a.reason} "
              f"-> tell the user, then continue with the next step.", file=sys.stderr)
    print(line)


if __name__ == "__main__":
    main()
