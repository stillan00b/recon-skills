#!/usr/bin/env python3
"""Consolidate every skill's owned-apex hand-off file into one list (stdlib only).

Reads recon/<project>/*/apexes-owned.txt (one registrable apex per line, written by
recon-acquisition-search, apex-discovery, reverse-whois-recon, cert-recon and
recon-tenant-domains) and writes:

    recon/<project>/apex/apexes-all-owned.txt          sorted unique apexes, ASCII, LF, no BOM
    recon/<project>/apex/apexes-all-owned-sources.tsv  apex<TAB>comma-separated skill folders

Input files may be UTF-8 with or without BOM, LF or CRLF; blank lines and lines
starting with '#' are ignored; anything after the first whitespace on a line is
ignored; non-ASCII (IDN) apexes are converted to punycode. Safe to re-run: run it
again after every pivot skill (reverse-whois-recon, cert-recon, asn-recon,
recon-tenant-domains) adds or updates its apexes-owned.txt.

Usage:
    python3 scripts/merge_apexes.py recon/<project>
"""
import argparse
import glob
import os
import sys


def normalise(line):
    token = line.strip().split()[0] if line.strip() else ""
    if not token or token.startswith("#"):
        return None
    token = token.lower().rstrip(".")
    if not token.isascii():
        try:
            token = token.encode("idna").decode("ascii")
        except UnicodeError:
            print(f"skip (not a valid IDN): {token!r}", file=sys.stderr)
            return None
    return token or None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project_dir", help="the recon/<project> folder")
    args = ap.parse_args()

    root = os.path.normpath(args.project_dir)
    if not os.path.isdir(root):
        sys.exit(f"not a directory: {root}")

    sources = {}
    files = sorted(glob.glob(os.path.join(root, "*", "apexes-owned.txt")))
    for path in files:
        skill = os.path.basename(os.path.dirname(path))
        count = 0
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            for line in fh:
                apex = normalise(line)
                if apex:
                    sources.setdefault(apex, set()).add(skill)
                    count += 1
        print(f"{skill}/apexes-owned.txt: {count} apexes", file=sys.stderr)

    if not files:
        print(f"no */apexes-owned.txt found under {root}", file=sys.stderr)

    outdir = os.path.join(root, "apex")
    os.makedirs(outdir, exist_ok=True)
    merged = sorted(sources)
    with open(os.path.join(outdir, "apexes-all-owned.txt"), "w", encoding="ascii", newline="\n") as out:
        out.writelines(a + "\n" for a in merged)
    with open(os.path.join(outdir, "apexes-all-owned-sources.tsv"), "w", encoding="ascii", newline="\n") as out:
        out.writelines(f"{a}\t{','.join(sorted(sources[a]))}\n" for a in merged)
    print(f"{len(merged)} unique owned apexes -> {os.path.join(outdir, 'apexes-all-owned.txt')}", file=sys.stderr)


if __name__ == "__main__":
    main()
