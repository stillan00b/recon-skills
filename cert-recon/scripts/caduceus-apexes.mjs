#!/usr/bin/env node
// Extract new apex domains from Caduceus (and tlsx) certificate output. Node >= 18, stdlib only.
//
// Caduceus scans raw IP space on :443 and dumps every name in each cert it finds. This turns that
// stream into (a) a deduped hostname list and (b) the NEW apexes it revealed -- the whole point of
// sweeping an org's ASN ranges, since a cert on an owned IP names domains that DNS enumeration of
// the seed apex can never reach.
//
// Prefer JSONL input (`caduceus -j`): it carries the cert Subject Organization, which is the
// attribution evidence that plain hostname output throws away. Plain one-name-per-line files
// (e.g. `tlsx -san -cn -resp-only` output) are accepted too and can be mixed in.
//
//   node caduceus-apexes.mjs --in caduceus.jsonl [--in names-from-hosts.txt ...]
//                            [--known apexes.txt] [--out-dir recon/<project>/certs] [--plain]
//
// --out-dir defaults to the current directory; the cert-recon skill always passes
// recon/<project>/certs (package layout).
//
// --in may be repeated or given a comma-separated list; missing/empty inputs are skipped with a
// warning (at least one readable input is required).
//
// Writes: cert-hostnames.txt, new-apex-candidates.txt, apex-evidence.tsv,
//         internal-name-candidates.txt

import fs from 'node:fs'
import path from 'node:path'

const argv = process.argv.slice(2)
const arg = (n, d) => { const i = argv.indexOf(n); return i >= 0 && argv[i + 1] ? argv[i + 1] : d }
const argAll = (n) => {
  const out = []
  argv.forEach((a, i) => { if (a === n && argv[i + 1]) out.push(...argv[i + 1].split(',').map((s) => s.trim()).filter(Boolean)) })
  return out
}
const has = (n) => argv.includes(n)

const USAGE = 'usage: node caduceus-apexes.mjs --in <caduceus.jsonl|names.txt> [--in more.txt ...] [--known apexes.txt] [--out-dir dir] [--plain]'
if (has('-h') || has('--help')) { console.log(USAGE); process.exit(0) }

const inFiles = argAll('--in')
const knownFile = arg('--known')
const outDir = arg('--out-dir', '.')
if (!inFiles.length) { console.error(USAGE); process.exit(2) }

// Multi-part public suffixes. Not the full PSL -- the subset that actually shows up in corporate
// certs. A miss here yields a too-short apex (e.g. "co.uk"), which the guard below rejects rather
// than emitting as a candidate.
const MULTI = new Set([
  'co.uk','org.uk','ac.uk','gov.uk','me.uk','net.uk','sch.uk',
  'com.au','net.au','org.au','edu.au','gov.au','id.au',
  'co.jp','or.jp','ne.jp','ac.jp','go.jp','co.kr','or.kr',
  'com.br','com.mx','com.ar','com.co','com.pe','com.ve',
  'co.nz','net.nz','org.nz','govt.nz',
  'co.za','org.za','net.za','co.in','net.in','org.in','gov.in',
  'com.cn','net.cn','org.cn','gov.cn','com.hk','com.tw','com.sg','com.my','com.tr',
  'co.il','com.es','com.pl','com.ua','com.ru','co.id','com.ph','com.vn',
  'gov.au','gov.br','edu.cn','edu.hk','edu.sg','ac.at','co.at','or.at',
  'com.pk','com.sa','com.eg','com.ng','co.ke','com.gh',
  's3.amazonaws.com','cloudfront.net','azurewebsites.net','elb.amazonaws.com'
])

const HOSTNAME = /^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/

function normalize(raw) {
  if (typeof raw !== 'string') return null
  let h = raw.trim().toLowerCase()
  if (h.startsWith('*.')) h = h.slice(2)      // a wildcard names its parent zone
  h = h.replace(/\.$/, '')                     // trailing root dot
  if (!h || h.length > 253) return null
  if (!HOSTNAME.test(h)) return null           // drops IPs, emails, spaces, junk
  if (/^\d+(\.\d+)*$/.test(h)) return null     // bare IPv4
  return h
}

function apexOf(host) {
  const p = host.split('.')
  if (p.length < 2) return null
  const last2 = p.slice(-2).join('.')
  const last3 = p.slice(-3).join('.')
  if (MULTI.has(last3) && p.length >= 4) return p.slice(-4).join('.')
  if (MULTI.has(last2) && p.length >= 3) return last3
  return last2
}

// Read as UTF-8 and drop a leading BOM (Windows PowerShell 5.1 `-Encoding utf8` writes one).
const readText = (f) => fs.readFileSync(f, 'utf8').replace(/^﻿/, '')

const lines = []
for (const f of inFiles) {
  if (!fs.existsSync(f)) { console.error(`caduceus-apexes: skipping missing input ${f}`); continue }
  lines.push(...readText(f).split(/\r?\n/).filter((l) => l.trim()))
}
if (!inFiles.some((f) => fs.existsSync(f))) { console.error('caduceus-apexes: no readable --in file'); process.exit(1) }

// Names that only resolve inside a private network -- high-signal findings for manual review.
const INTERNAL = /\.(internal|intranet|local|localdomain|lan|corp|home|private|test|example|invalid|home\.arpa)$/

// host -> Set of cert Subject Organizations that vouched for it
const hosts = new Map()
const add = (h, org) => {
  const n = normalize(h)
  if (!n) return
  if (!hosts.has(n)) hosts.set(n, new Set())
  if (org) for (const o of [].concat(org)) if (o) hosts.get(n).add(String(o).trim())
}

let parsedJson = 0
for (const line of lines) {
  if (!has('--plain') && line.startsWith('{')) {
    try {
      const r = JSON.parse(line)
      parsedJson++
      const names = new Set([...(r.domains || []), ...(r.san || []), r.commonName].filter(Boolean))
      for (const n of names) add(n, r.org)
      continue
    } catch { /* fall through to plain */ }
  }
  add(line, null)
}

const known = new Set()
if (knownFile && fs.existsSync(knownFile)) {
  for (const l of readText(knownFile).split(/\r?\n/)) {
    const n = normalize(l)
    if (n) { known.add(n); const a = apexOf(n); if (a) known.add(a) }
  }
}

// apex -> { hosts:Set, orgs:Set }
const apexes = new Map()
for (const [h, orgs] of hosts) {
  const a = apexOf(h)
  if (!a || a.split('.').length < 2) continue
  if (MULTI.has(a)) continue                   // guard: a bare public suffix is not an apex
  if (!apexes.has(a)) apexes.set(a, { hosts: new Set(), orgs: new Set() })
  const e = apexes.get(a)
  e.hosts.add(h)
  for (const o of orgs) e.orgs.add(o)
}

const newApexes = [...apexes.keys()].filter((a) => !known.has(a)).sort()
const allHosts = [...hosts.keys()].sort()

fs.mkdirSync(outDir, { recursive: true })
const w = (f, s) => fs.writeFileSync(path.join(outDir, f), s.length ? s.join('\n') + '\n' : '', 'utf8')

const internalHosts = allHosts.filter((h) => INTERNAL.test(h) || /(^|\.)(corp|internal|intranet)\./.test(h))

w('cert-hostnames.txt', allHosts)
w('new-apex-candidates.txt', newApexes)
w('internal-name-candidates.txt', internalHosts)
w('apex-evidence.tsv', [
  'apex\thostnames\tcert_orgs\tsample_hosts',
  ...newApexes.map((a) => {
    const e = apexes.get(a)
    return [a, e.hosts.size, [...e.orgs].join('; ') || '-', [...e.hosts].slice(0, 5).join(', ')].join('\t')
  })
])

console.log(`caduceus-apexes: ${lines.length} lines in (${parsedJson} jsonl)`)
console.log(`  hostnames:          ${allHosts.length}`)
console.log(`  apexes seen:        ${apexes.size}`)
console.log(`  NEW apex candidates: ${newApexes.length}  -> ${path.join(outDir, 'new-apex-candidates.txt')}`)
console.log(`  evidence (orgs):     ${path.join(outDir, 'apex-evidence.tsv')}`)
console.log(`  internal-looking:    ${internalHosts.length}  -> ${path.join(outDir, 'internal-name-candidates.txt')}`)
