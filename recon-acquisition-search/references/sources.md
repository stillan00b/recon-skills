# Corporate-entity source cookbook

Ordered by evidentiary strength. A name from tier 1 is proof of ownership; a name from tier 4 is a lead.

---

## Tier 1 — Regulatory filings (authoritative)

### SEC EDGAR: Exhibit 21, "Subsidiaries of the Registrant"

The single best source for a US-listed parent. Every 10-K carries an Exhibit 21 listing subsidiaries and their jurisdiction of incorporation. It is a legally-required, comprehensive list — no guessing.

Resolve the CIK from a ticker or name:

```
https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company=tesla&type=10-K&dateb=&owner=include&count=40
```

Machine-readable company tickers → CIK map:

```
https://www.sec.gov/files/company_tickers.json
```

List a company's filings (JSON, no key needed — send a descriptive User-Agent):

```
https://data.sec.gov/submissions/CIK##########.json     (CIK zero-padded to 10 digits)
```

Full-text search for the exhibit itself (EDGAR full-text search covers 2001 onward):

```
https://efts.sec.gov/LATEST/search-index?q=%22Subsidiaries%20of%20the%20Registrant%22&forms=10-K&entityName=<company>   (JSON API)
https://www.sec.gov/edgar/search/#/q=%22Subsidiaries%20of%20the%20Registrant%22&forms=10-K                              (browser UI)
```

SEC asks automated clients to send a descriptive `User-Agent` (e.g. `recon-research <your-contact>`) and to stay under 10 requests/second.

Practical path: find the latest 10-K accession number in the submissions JSON, open its filing index, and fetch the file named `*ex21*` / `*ex-21*`.

```
https://www.sec.gov/Archives/edgar/data/<cik>/<accession-no-dashes>/
```

**Pull several years of 10-Ks.** Diffing Exhibit 21 across years shows both *new* subsidiaries (acquisitions) and *disappeared* ones (divestitures or mergers) — this is how you build the timeline in step 26 of SKILL.md.

Other useful EDGAR forms:
- **8-K Item 2.01** — completion of acquisition or disposition of assets. Dated, definitive.
- **S-4** — registration for a merger; contains the full target description.
- **SC 13D/G** — >5% ownership stakes in another company.
- **DEF 14A** — proxy, sometimes names business units.

### Non-US registries

| Jurisdiction | Source |
|---|---|
| UK | Companies House (`find-and-update.company-information.service.gov.uk`) — group structure, filing history, and *previous names* |
| EU | national business registers via e-Justice / BRIS |
| Germany | Unternehmensregister / Handelsregister |
| Japan | EDINET (annual securities reports) |
| Canada | SEDAR+ |
| Australia | ASIC |
| Global IDs | GLEIF LEI (`api.gleif.org`) — **`/relationship-records` gives direct/ultimate parent edges**, machine-readable and cross-border |

GLEIF is underused and excellent for multinationals:

```
https://api.gleif.org/api/v1/lei-records?filter[entity.legalName]=<name>
https://api.gleif.org/api/v1/lei-records/<LEI>/direct-children
```

---

## Tier 2 — Structured open data

### Wikidata SPARQL (`https://query.wikidata.org/`)

Subsidiaries and owned entities of a company, transitively:

```sparql
SELECT ?child ?childLabel ?website ?inception WHERE {
  wd:Q478214 (wdt:P355|wdt:P199|^wdt:P749)+ ?child .   # P355 subsidiary, P199 business division, P749 parent org
  OPTIONAL { ?child wdt:P856 ?website. }               # P856 official website
  OPTIONAL { ?child wdt:P571 ?inception. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
```

Replace `wd:Q478214` (Tesla) with the target's Q-ID (search the name on `https://www.wikidata.org/` to find it). `P856 official website` gives you the **domain directly** — this is the fastest entity→domain hop that exists (step 14 of SKILL.md). Wikidata edges are crowd-edited: treat a hit as tier 2 evidence and look for a filing or press release before marking it OWNED.

To run the query without a browser, send it to the endpoint `https://query.wikidata.org/sparql?format=json&query=<url-encoded query>` with a descriptive `User-Agent`.

Also useful: `P1830` (owner of), `P127` (owned by), `P1448` (official name), `P1813` (short name), `P1889` (different from — avoids confusing same-named companies).

### OpenCorporates

`https://opencorporates.com/companies?q=<name>` — corporate registry aggregation across jurisdictions, including *previous names* and officer overlaps. Rate-limited without a key; use for spot checks, not bulk.

---

## Tier 3 — Curated M&A databases

- **Crunchbase** — `https://www.crunchbase.com/organization/<slug>/acquisitions` (the acquisition list is usually visible without a login)
- **Tracxn**, **CB Insights**, **PitchBook** — similar; partial visibility
- **Wikipedia** — `List of mergers and acquisitions by <company>` exists for most large acquirers and is generally well-cited. Follow the citations to press releases (tier 1-adjacent); do not cite Wikipedia itself as evidence.
- **Company "About / Our Brands / Our Companies" pages** — surprisingly authoritative and often lists brands no filing names.
- **The company's own newsroom** — `<company>.com/press`, `/newsroom`, `/blog` filtered for "acquisition".

---

## Tier 4 — Press and search (leads, then corroborate)

Web search query patterns that work:

```
"<company>" acquires
"<company>" "has acquired"
"<company>" completes acquisition of
"joins <company>"                      # the acquired company's own announcement
"has been acquired by <company>"
"a <company> company"                  # very common tagline on acquired brands' sites
"part of <company>"
"<company>" "wholly owned subsidiary"
"<company>" divests OR sells OR "spins off"      # for the DIVESTED bucket
site:linkedin.com/company "<company>" acquired
```

The tagline searches (`"a <company> company"`, `"part of <company>"`) are the highest-yield of these — acquired subsidiaries put that string in their own site footer, so a search hit is simultaneously the lead *and* the ownership evidence.

Trade press by sector: TechCrunch, Reuters, Bloomberg, and the industry-specific outlets (e.g. automotive, medtech) that cover small acquisitions the majors ignore. Small acquisitions are exactly the ones with weak infrastructure.

---

## Entity → domain hop

Once an entity name is known:

1. **Wikidata P856** (official website) if the entity has a Q-ID — instant.
2. The **acquisition press release** almost always links the acquired company's site.
3. **LinkedIn company page → Website field.**
4. **crt.sh by organization**: `https://crt.sh/?O=<Legal+Entity+Name>` — certificates issued to that legal name, revealing domains no article mentions. Use the *full legal name* including `Inc`, `GmbH`, `Ltd`.
5. **WHOIS registrant org** = the entity's legal name → hand to `reverse-whois-recon` for a reverse lookup.
6. Wayback Machine on the entity's old site (`web.archive.org`) when the current domain redirects away — the archived footer and asset URLs name sibling domains.

## Traps

- **Same-name different-company.** `Cylon` the building-controls firm ≠ `Cylon` anything else. Confirm via jurisdiction, sector, or a filing before adding a domain.
- **Announced ≠ closed.** Deals get abandoned or blocked by regulators. Require a completion source, not just an intent-to-acquire headline.
- **Asset purchases vs. entity purchases.** Buying a product line does not always transfer the domain. Verify the domain moved.
- **Divestitures.** Cross-check every historical acquisition against later sales; Exhibit 21 year-over-year diffs catch these.
- **Minority stakes and JVs** are not ownership. Flag separately; most programs exclude them.
- **Regional licensees / franchisees** carry the brand but are independent companies. Very common trap for hospitality, automotive, and retail targets.
