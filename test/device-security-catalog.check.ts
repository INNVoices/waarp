import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { matchesCatalogRule, parseSecurityCatalog } from '../src/shared/device-security-catalog'
import { loadSecurityCatalog, verifySecurityCatalog } from '../src/main/device-security-catalog'
const path = 'src/shared/device-security/'
const bytes = readFileSync(path + 'catalog.tsv')
const shipped = verifySecurityCatalog(bytes)!
assert.equal(shipped.observations.length, 6)
assert.equal(shipped.rules.length, 0)
assert.deepEqual(loadSecurityCatalog(process.cwd(), false), shipped)
assert.equal(loadSecurityCatalog(process.cwd(), true), null)
assert.equal(verifySecurityCatalog(Buffer.concat([bytes, Buffer.from('\n')])), null)
const fixture = readFileSync(path + 'catalog-fixture.tsv', 'utf8')
const parsed = parseSecurityCatalog(fixture)!
assert.equal(parsed.observations.length, 1)
assert.equal(parsed.rules.length, 4)
const [android, windows, exe, profile] = parsed.rules
const date = '2026-12-05'
assert(matchesCatalogRule(android, android, date))
assert(matchesCatalogRule(profile, profile, date))
assert(matchesCatalogRule(exe, exe, date))
assert(matchesCatalogRule(windows, windows, date, 'collector.example.invalid'))
for (const rule of parsed.rules) {
  assert(!matchesCatalogRule(rule, null, date, rule.destination))
  assert(!matchesCatalogRule(rule, { ...rule, proof: 'wrong' }, date, rule.destination))
  assert(!matchesCatalogRule(rule, { ...rule, build: 'unknown' }, date, rule.destination))
  assert(!matchesCatalogRule(rule, { ...rule, identity: 'other' }, date, rule.destination))
  assert(!matchesCatalogRule(rule, rule, '2027-01-01', rule.destination))
  assert(!matchesCatalogRule(rule, rule, '2025-12-31', rule.destination))
  assert(!matchesCatalogRule(rule, rule, '2026-02-30', rule.destination))
}
assert(!matchesCatalogRule(windows, windows, date))
assert(!matchesCatalogRule(windows, windows, date, 'api.example.invalid'))
for (const invalid of [
  fixture.replace('catalog\t1', 'catalog\t2'),
  fixture.replace('fixture-windows', 'fixture-android'),
  fixture.replace('collector.example.invalid', '*.example.invalid'),
  fixture.replace('collector.example.invalid', '192.0.2.1'),
  fixture.replace('\twarn\t', '\tdirect\t'),
  fixture.replace('2026-01-01', '2026-02-30'),
  fixture.replace('1.2.3.4', '65536.2.3.4'),
  fixture.replace('synthetic functional check', ''),
  fixture.replace('\t1\n', '\t1\textra\n'),
  fixture.replaceAll('\n', '\r\n'), fixture.slice(0, -1)
]) assert.equal(parseSecurityCatalog(invalid), null)
console.log('device-security catalog: Windows contract and offline pinned asset PASS')
