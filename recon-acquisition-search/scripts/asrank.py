#!/usr/bin/env python3
"""Look up an organization on CAIDA AS Rank and list the ASNs registered to it.

Usage:
    python asrank.py "T-Mobile USA"          # search orgs by name, list each match's ASNs
    python asrank.py --org-id 835d840e52     # list ASNs for one exact org
    python asrank.py "T-Mobile" --orgs-only  # just show matching orgs (to pick the right one)
    python asrank.py "T-Mobile" -o out.json  # also write the JSON to a UTF-8 file

Output is JSON on stdout (and optionally a file). Stdlib only. Same data as the freeform search box on
https://asrank.caida.org, via its public GraphQL API.
"""
import argparse
import json
import sys
import urllib.request

API = "https://api.asrank.caida.org/v2/graphql"


def gql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(
        API, data=body,
        headers={"Content-Type": "application/json", "User-Agent": "asrank-lookup"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        out = json.load(resp)
    if out.get("errors"):
        sys.exit("AS Rank API error: " + json.dumps(out["errors"]))
    return out["data"]


def search_orgs(name, limit):
    q = """query($name: String, $first: Int) {
      organizations(first: $first, name: $name) {
        totalCount
        edges { node { orgId orgName rank country { iso } members { numberAsns } } }
      }
    }"""
    data = gql(q, {"name": name, "first": limit})["organizations"]
    return [
        {
            "org_id": n["orgId"],
            "org_name": n["orgName"],
            "country": (n.get("country") or {}).get("iso"),
            "rank": n.get("rank"),
            "asn_count": (n.get("members") or {}).get("numberAsns"),
        }
        for n in (e["node"] for e in data["edges"])
    ]


def org_asns(org_id):
    q = """query($id: String!, $first: Int, $offset: Int) {
      organization(orgId: $id) {
        orgId orgName
        members { asns(first: $first, offset: $offset) {
          totalCount edges { node { asn asnName rank } }
        } }
      }
    }"""
    asns, offset, page = [], 0, 200
    while True:
        org = gql(q, {"id": org_id, "first": page, "offset": offset})["organization"]
        if not org:
            sys.exit(f"No organization with orgId {org_id}")
        conn = org["members"]["asns"]
        asns += [
            {"asn": int(e["node"]["asn"]), "as_name": e["node"]["asnName"]}
            for e in conn["edges"]
        ]
        offset += page
        if offset >= conn["totalCount"] or not conn["edges"]:
            break
    return {"org_id": org["orgId"], "org_name": org["orgName"], "asns": asns}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("name", nargs="?", help="org name (substring match)")
    p.add_argument("--org-id", help="exact AS Rank orgId")
    p.add_argument("--orgs-only", action="store_true", help="list matching orgs, no ASNs")
    p.add_argument("--limit", type=int, default=25, help="max orgs to return (default 25)")
    p.add_argument("-o", "--output", help="also write the JSON to this file (UTF-8)")
    a = p.parse_args()

    if a.org_id:
        result = {"organizations": [org_asns(a.org_id)]}
    elif a.name:
        orgs = search_orgs(a.name, a.limit)
        if not a.orgs_only:
            for o in orgs:
                o["asns"] = org_asns(o["org_id"])["asns"]
        result = {"query": a.name, "organizations": orgs}
    else:
        p.error("give an org name or --org-id")
    json.dump(result, sys.stdout, indent=2)
    print()
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
            fh.write("\n")


if __name__ == "__main__":
    main()
