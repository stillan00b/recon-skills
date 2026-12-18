#!/usr/bin/env python3
"""run_coverage.py - offline: turn the engagement's run ledger (and the audit, when one
exists) into the report's "Run Coverage" section. Makes no network requests. Python 3
stdlib only; any OS.

Reads   <project-dir>/run-ledger.jsonl   (written by scripts/ledger.py of every recon skill)
        <project-dir>/audit.json or AUDIT.md   (written by the independent auditor, if run)
Writes  <outdir>/run-coverage.html   section markup: append it verbatim to the END of the
                                     {{METHODOLOGY}} value (it closes section 07 and opens 08)
        <outdir>/run-coverage.md     "Performed / Not performed" table for the chat report
        <outdir>/run-coverage.json   the same data for scripts

The section lists every tool / technique of the WHOLE engagement (all skills, all targets)
whose final ledger status is failed or not-performed, with the reason and the install
attempt, plus every FAILED / NOT PERFORMED / NO EVIDENCE item of the audit. When the same
skill + target + step + tool was logged more than once, the last entry counts (a step that
failed and was later re-run successfully is not listed). A missing ledger is stated
explicitly in the section.

Usage (from the skill folder):
    python3 scripts/run_coverage.py --project-dir recon/<project> --outdir recon/<project>/asm
    python3 scripts/run_coverage.py --project-dir recon/<project> --outdir recon/<project>/asm \
        --update-html recon/<project>/asm/asm-<target>-<date>.html
--update-html replaces the section already inside a built report (between the
RUN-COVERAGE markers) and prints "report section: changed" or "unchanged".
Exit code 0; 2 when --update-html finds no RUN-COVERAGE markers in the file.
"""
import argparse
import html
import json
import os
import re
import sys

BEGIN = "<!-- RUN-COVERAGE:BEGIN -->"
END = "<!-- RUN-COVERAGE:END -->"
BAD = ("failed", "not-performed")
AUDIT_BAD = ("FAILED", "NOT PERFORMED", "NO EVIDENCE")
PILL = {"failed": "pill-5xx", "not-performed": "pill-4xx",
        "FAILED": "pill-5xx", "NOT PERFORMED": "pill-4xx", "NO EVIDENCE": "pill-other"}


def esc(v):
    return html.escape(str(v if v is not None else ""), quote=False).encode("ascii", "xmlcharrefreplace").decode("ascii")


def load_ledger(path):
    """Return (entries, unparseable line count) or (None, 0) when the file is missing."""
    if not os.path.isfile(path):
        return None, 0
    rows, bad = [], 0
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except ValueError:
                bad += 1
                continue
            if isinstance(obj, dict):
                rows.append(obj)
            else:
                bad += 1
    return rows, bad


def final_entries(rows):
    """Last entry per skill + target + step + tool, in first-seen order."""
    last, order = {}, []
    for r in rows:
        key = (r.get("skill", ""), r.get("target", ""), r.get("step", ""), r.get("tool", ""))
        if key not in last:
            order.append(key)
        last[key] = r
    return [last[k] for k in order]


def load_audit(project_dir):
    """Return (items, source name) from audit.json, else from the tables of AUDIT.md."""
    pj = os.path.join(project_dir, "audit.json")
    pm = os.path.join(project_dir, "AUDIT.md")
    if os.path.isfile(pj):
        try:
            with open(pj, encoding="utf-8-sig", errors="replace") as fh:
                data = json.load(fh)
            items = []
            for it in (data.get("items") or []) if isinstance(data, dict) else []:
                verdict = str(it.get("verdict", "")).strip().upper().replace("-", " ").replace("_", " ")
                if verdict in AUDIT_BAD:
                    items.append({"skill": it.get("skill", ""), "target": it.get("target", ""),
                                  "step": it.get("step", ""), "tool": it.get("tool", ""),
                                  "verdict": verdict, "reason": it.get("reason", ""),
                                  "install_attempt": it.get("install_attempt", ""),
                                  "fix": it.get("fix", "")})
            return items, "audit.json"
        except (ValueError, OSError):
            pass  # fall back to AUDIT.md
    if os.path.isfile(pm):
        items = []
        with open(pm, encoding="utf-8-sig", errors="replace") as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln.startswith("|"):
                    continue
                cells = [c.strip().strip("*`").strip() for c in ln.strip("|").split("|")]
                idx = next((i for i, c in enumerate(cells)
                            if c.upper().replace("-", " ") in AUDIT_BAD), None)
                if idx is None:
                    continue
                before, after = cells[:idx], cells[idx + 1:]
                before = (before + ["", "", "", ""])[:4] if len(before) <= 4 else \
                    before[:3] + [" / ".join(before[3:])]
                items.append({"skill": before[0], "target": before[1], "step": before[2],
                              "tool": before[3], "verdict": cells[idx].upper().replace("-", " "),
                              "reason": after[0] if after else "",
                              "install_attempt": after[1] if len(after) > 1 else "",
                              "fix": after[-1] if len(after) > 2 else ""})
        return items, "AUDIT.md"
    return None, None


def reason_cell(reason, install, fix=""):
    parts = [esc(reason) if reason else "no reason recorded"]
    if install:
        parts.append("Install tried: " + esc(install))
    if fix:
        parts.append("Fix: " + esc(fix))
    return "<br>".join(parts)


def table(rows, status_key):
    out = ['      <table class="asm-vendor">',
           "        <thead>",
           "          <tr><th>Skill</th><th>Target</th><th>Step / technique</th><th>Tool</th>"
           "<th>Status</th><th>Reason</th></tr>",
           "        </thead>",
           "        <tbody>"]
    for r in rows:
        status = r.get(status_key, "")
        out.append(
            '          <tr><td class="vendor">%s</td><td class="vhosts">%s</td><td>%s</td>'
            '<td class="vhosts">%s</td><td><span class="pill %s">%s</span></td><td>%s</td></tr>' % (
                esc(r.get("skill") or "-"), esc(r.get("target") or "-"), esc(r.get("step") or "-"),
                esc(r.get("tool") or "-"), PILL.get(status, "pill-other"), esc(status.upper().replace("-", " ")),
                reason_cell(r.get("reason"), r.get("install_attempt"), r.get("fix", ""))))
    out += ["        </tbody>", "      </table>"]
    return out


def build_fragment(data):
    L = [BEGIN + "</div>",
         "    </section>",
         "",
         "    <!-- 8. RUN COVERAGE -->",
         '    <section class="asm-section">',
         '      <h2><span class="sec-num">08</span> Run Coverage</h2>']
    if data["ledger_found"]:
        L.append('      <p class="asm-vendor-note">%s</p>' % esc(data["headline"]))
        if data["ledger_problems"]:
            L += table(data["ledger_problems"], "status")
    else:
        L.append('      <p class="asm-vendor-note"><strong>Run ledger not found.</strong> %s</p>' % esc(data["headline"]))
    if data["audit_source"]:
        L.append('      <p class="asm-vendor-note">%s</p>' % esc(data["audit_headline"]))
        if data["audit_problems"]:
            L += table(data["audit_problems"], "verdict")
    else:
        L.append('      <p class="asm-vendor-note">%s</p>' % esc(data["audit_headline"]))
    L.append('      <div class="asm-method">%s' % "<br>".join(esc(x) for x in data["notes"]) + END)
    return "\n".join(L)


def md_cell(v):
    return str(v if v is not None else "").replace("|", "/").replace("\n", " ").strip() or "-"


def build_md(data, skill):
    L = ["# Performed / Not performed", "", data["headline"], ""]
    L += ["## This skill (%s): every ledger entry" % skill, "",
          "| Step | Tool / technique | Target | Status | Count | Reason | Install attempt |",
          "|---|---|---|---|---|---|---|"]
    own = [r for r in data["all_final"] if r.get("skill") == skill]
    for r in own:
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            md_cell(r.get("step")), md_cell(r.get("tool")), md_cell(r.get("target")),
            md_cell(r.get("status")), md_cell(r.get("count")), md_cell(r.get("reason")),
            md_cell(r.get("install_attempt"))))
    if not own:
        L.append("| - | - | - | no ledger entries for this skill | - | - | - |")
    L += ["", "## Whole engagement: failed / not performed", "",
          "| Skill | Target | Step | Tool / technique | Status | Reason | Install attempt |",
          "|---|---|---|---|---|---|---|"]
    for r in data["ledger_problems"]:
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            md_cell(r.get("skill")), md_cell(r.get("target")), md_cell(r.get("step")),
            md_cell(r.get("tool")), md_cell(r.get("status")), md_cell(r.get("reason")),
            md_cell(r.get("install_attempt"))))
    if not data["ledger_problems"]:
        L.append("| - | - | - | - | %s | - | - |" % ("none" if data["ledger_found"] else "ledger missing"))
    L += ["", "## Audit: " + data["audit_headline"], ""]
    if data["audit_problems"]:
        L += ["| Skill | Target | Step | Tool / technique | Verdict | Reason | Install attempt | Fix |",
              "|---|---|---|---|---|---|---|---|"]
        for r in data["audit_problems"]:
            L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % tuple(
                md_cell(r.get(k)) for k in ("skill", "target", "step", "tool", "verdict",
                                            "reason", "install_attempt", "fix")))
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Build the report's Run Coverage section from the run ledger")
    ap.add_argument("--project-dir", required=True, help="recon/<project> folder holding run-ledger.jsonl")
    ap.add_argument("--outdir", help="where to write run-coverage.* (default: <project-dir>/asm)")
    ap.add_argument("--skill", default="asm-report", help="skill whose full entry list goes into run-coverage.md")
    ap.add_argument("--update-html", help="built report whose Run Coverage section is replaced in place")
    a = ap.parse_args()
    outdir = a.outdir or os.path.join(a.project_dir, "asm")
    os.makedirs(outdir, exist_ok=True)

    ledger_path = os.path.join(a.project_dir, "run-ledger.jsonl")
    rows, unparseable = load_ledger(ledger_path)
    shown = ledger_path.replace("\\", "/")
    data = {"ledger_found": rows is not None, "ledger_path": shown, "notes": []}
    if rows is None:
        data.update(all_final=[], ledger_problems=[], counts={})
        data["headline"] = (
            "%s does not exist, so this report cannot state which tools or techniques failed or "
            "were not performed during the engagement. Coverage of the recon behind this report "
            "is unverified: treat every absence of data as possibly a step that did not run." % shown)
        data["notes"].append("Source: %s (missing)." % shown)
    else:
        final = final_entries(rows)
        problems = [r for r in final if r.get("status") in BAD]
        problems.sort(key=lambda r: (BAD.index(r.get("status")),))
        counts = {}
        for r in final:
            counts[r.get("status", "?")] = counts.get(r.get("status", "?"), 0) + 1
        superseded = len(rows) - len(final)
        skills = sorted({r.get("skill", "") for r in final if r.get("skill")})
        data.update(all_final=final, ledger_problems=problems, counts=counts)
        if problems:
            data["headline"] = (
                "%d of %d logged steps, tools and techniques across the engagement failed or were "
                "not performed (%d failed, %d not performed). The results in this report do not "
                "cover what these would have found." % (
                    len(problems), len(final), counts.get("failed", 0), counts.get("not-performed", 0)))
        else:
            data["headline"] = (
                "All %d logged steps, tools and techniques across the engagement completed; the run "
                "ledger holds no failed or not-performed entry." % len(final))
        data["notes"].append("Source: %s, %d entries (%d after keeping the last entry per skill + "
                             "target + step + tool; %d earlier attempts superseded)." % (
                                 shown, len(rows), len(final), superseded))
        data["notes"].append("Status counts: " + ", ".join(
            "%s %d" % (k, v) for k, v in sorted(counts.items())) + ".")
        data["notes"].append("Skills with ledger entries: " + (", ".join(skills) or "none") + ".")
        if unparseable:
            data["notes"].append("%d ledger line(s) could not be parsed and were ignored." % unparseable)

    audit_items, audit_source = load_audit(a.project_dir)
    data["audit_source"] = audit_source
    data["audit_problems"] = audit_items or []
    if audit_source is None:
        data["audit_headline"] = ("No independent audit file (AUDIT.md) exists for this project: steps that "
                                  "were skipped without any ledger entry cannot be detected from the ledger alone.")
        data["notes"].append("Audit: %s/AUDIT.md not present." % a.project_dir.replace("\\", "/"))
    else:
        n = len(data["audit_problems"])
        data["audit_headline"] = (
            "Independent audit (%s): %d item(s) judged FAILED, NOT PERFORMED or NO EVIDENCE "
            "(no ledger entry and no output: silently skipped)." % (audit_source, n) if n else
            "Independent audit (%s): no FAILED, NOT PERFORMED or NO EVIDENCE item." % audit_source)
        data["notes"].append("Audit source: %s/%s." % (a.project_dir.replace("\\", "/"), audit_source))

    fragment = build_fragment(data)
    paths = {k: os.path.join(outdir, "run-coverage." + k) for k in ("html", "md", "json")}
    with open(paths["html"], "w", encoding="utf-8", newline="\n") as fh:
        fh.write(fragment + "\n")
    with open(paths["md"], "w", encoding="utf-8", newline="\n") as fh:
        fh.write(build_md(data, a.skill))
    with open(paths["json"], "w", encoding="utf-8", newline="\n") as fh:
        json.dump({k: data[k] for k in ("ledger_found", "ledger_path", "headline", "counts",
                                        "ledger_problems", "audit_source", "audit_headline",
                                        "audit_problems", "notes")}, fh, indent=2)
        fh.write("\n")

    print("ledger found:        %s" % data["ledger_found"])
    print("failed/not-performed: %d (ledger)  %d (audit)" % (len(data["ledger_problems"]), len(data["audit_problems"])))
    print(data["headline"])
    for p in paths.values():
        print("wrote " + p)

    if a.update_html:
        with open(a.update_html, encoding="utf-8-sig", errors="replace", newline="") as fh:
            doc = fh.read()
        pat = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
        if not pat.search(doc):
            print("[!] no RUN-COVERAGE markers in %s: rebuild the report with run-coverage.html "
                  "appended to the METHODOLOGY value" % a.update_html, file=sys.stderr)
            sys.exit(2)
        new = pat.sub(lambda m: fragment, doc, count=1)
        if new != doc:
            with open(a.update_html, "w", encoding="utf-8", newline="") as fh:
                fh.write(new)
        print("report section: %s (%s)" % ("changed" if new != doc else "unchanged", a.update_html))


if __name__ == "__main__":
    main()
