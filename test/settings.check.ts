// Concurrent renderer/companion edits and repair of unavailable routes. Pure, no native IPC.
import { settingsPatchCurrent } from '../src/main/validate'
import { companionPatchSafe } from '../src/shared/companion'
import { DEFAULTS, assignFirstImportedProfile, migrate, readDisk } from '../src/main/store-core'
import type { Settings, Route } from '../src/shared/types'

let n = 0, failed = 0
const ok = (v: unknown, msg: string) => { n++; if (!v) { failed++; console.error('FAIL', msg) } }
const route: Route = { id: 'ext:test:app', kind: 'custom', name: 'App', value: 'app.example.com', owner: 'companion', via: 'missing', on: true }
const initial: Settings = { ...DEFAULTS, groups: [], routes: [route] }
const personal = { id: 'personal-one', source: 'personal' } as any
const publicProfile = { id: 'public-one', source: 'public' } as any
ok(assignFirstImportedProfile(initial, [], [personal]).rest === personal.id, 'first personal import becomes the default whole-device path')
ok(assignFirstImportedProfile(initial, [], [personal]).allVia === personal.id, 'first personal import is remembered as the last whole-device tunnel')
ok(assignFirstImportedProfile(initial, [], [publicProfile, personal]).rest === personal.id, 'public catalog entries are never selected as the first personal path')
ok(assignFirstImportedProfile({ ...initial, restExplicit: true }, [], [personal]).rest === 'direct', 'an explicit Direct choice survives first import')
ok(assignFirstImportedProfile(initial, [personal], [personal]).rest === 'direct', 'adding another profile never silently retargets the whole device')
ok(assignFirstImportedProfile(initial, [publicProfile], [personal]).rest === personal.id, 'a public catalog entry does not count as a prior personal import')
ok(assignFirstImportedProfile(initial, [{ id: 'missing-sub', source: 'personal', subMissing: true } as any], [personal]).rest === personal.id, 'a missing subscription entry does not count as a usable personal profile')
ok(assignFirstImportedProfile(initial, [{ id: 'revoked', source: 'personal', revoked: true } as any], [personal]).rest === personal.id, 'a revoked prior personal profile does not block the first usable import')
ok(assignFirstImportedProfile(initial, [], [{ id: 'revoked', source: 'personal', revoked: true } as any]).rest === 'direct', 'a revoked import is never selected as the default path')
ok(migrate({ routes: [], rest: 'direct' }).restExplicit === false, 'legacy default Direct without provenance is treated as implicit')
ok(migrate({ routes: [], rest: 'direct' }, 'first-personal').rest === 'first-personal', 'legacy modern Direct without provenance migrates to first personal profile')
ok(migrate({ routes: [], rest: 'direct', restExplicit: true }).restExplicit === true, 'explicit Direct provenance survives migration')
ok(migrate({ routes: [], rest: 'own' }).restExplicit === true, 'legacy non-Direct whole-device choice is preserved as explicit')
ok(migrate({ routes: [], ruDirect: true }).ruDirect === false, 'legacy regional Direct without provenance is not silently authorized')
ok(migrate({ routes: [], ruDirect: true, ruDirectExplicit: true }).ruDirect === true, 'explicit regional Direct survives migration')
ok(migrate({ apps: [], presets: [], custom: [] }, 'first-personal').rest === 'first-personal', 'legacy missing mode migrates the first imported personal profile to the whole-device path')
ok(migrate({ mode: 'only', apps: [], presets: [], custom: [] }, 'first-personal').rest === 'direct', 'legacy explicit cards-only mode preserves Direct')
const diskProfile = (id: string, source: string) => JSON.stringify({ kind: 'out', id, name: id, version: 'Trojan', host: 'example.org', port: 443,
  outbound: { type: 'trojan', server: 'example.org', server_port: 443, password: 'fixture' }, addedAt: 1, source })
const publicOnlyDisk = readDisk(JSON.stringify({ profiles: [diskProfile('public-first', 'public')], settings: { routes: [], rest: 'direct' } }), x => x)
ok(publicOnlyDisk.settings.rest === 'direct', 'a public-only saved library is never selected as the default personal path')
const mixedDisk = readDisk(JSON.stringify({ profiles: [diskProfile('public-first', 'public'), diskProfile('personal-second', 'personal')], settings: { routes: [], rest: 'direct' } }), x => x)
ok(mixedDisk.settings.rest === 'personal-second', 'migration selects the first usable personal profile, not the first saved catalog item')
ok(mixedDisk.settings.allVia === 'personal-second', 'disk migration remembers the first usable personal route')
const added = { ...route, id: 'ext:test:other', name: 'Other', value: 'other.example.com', via: 'own' }
const concurrent = { ...initial, routes: [...initial.routes, added] }
ok(!settingsPatchCurrent({ routes: [] }, initial, concurrent), 'stale full routes cannot remove a concurrently added route')
ok(!settingsPatchCurrent({ routes: [] }, initial, { ...initial, routes: [{ ...route, on: false }] }), 'stale routes cannot undo an edited rule')
ok(settingsPatchCurrent({ tray: false }, initial, concurrent), 'an unrelated concurrent route write does not block tray preference')
ok(settingsPatchCurrent({ routes: [added] }, concurrent, concurrent), 'explicit deletion from a fresh view remains possible')
ok(!settingsPatchCurrent({ routes: [] }, undefined, concurrent), 'a missing base cannot bypass concurrency validation')
ok(!settingsPatchCurrent({ routes: [] }, [], concurrent), 'an array is not a settings base')
ok(!settingsPatchCurrent({ routes: [], groups: [] }, initial, { ...initial, groups: [{ id: 'g-own', name: 'Own', policy: 'first', members: ['own'] }] }), 'multi-field write is rejected if any touched field changed')

const profiles = [{ id: 'own' }, { id: 'pub', source: 'public' }, { id: 'revoked', revoked: true }]
const changed = (change: Partial<Route>): Settings => ({ ...initial, routes: [{ ...route, ...change }] })
ok(companionPatchSafe({ ...initial, groups: [{ id: 'g-other', name: 'Other', policy: 'first', members: ['own'] }] }, initial, profiles), 'unavailable unchanged route does not freeze unrelated settings')
ok(companionPatchSafe(changed({ on: false }), initial, profiles), 'an unavailable companion route can be disabled')
ok(companionPatchSafe({ ...initial, routes: [] }, initial, profiles), 'an unavailable companion route can be deleted')
ok(companionPatchSafe(changed({ via: 'own' }), initial, profiles), 'an unavailable path can be repaired with a personal connection')
ok(!companionPatchSafe(initial, changed({ on: false }), profiles), 'an unavailable disabled path cannot be enabled')
ok(!companionPatchSafe(changed({ via: 'pub' }), initial, profiles), 'a public replacement is rejected')
ok(!companionPatchSafe(changed({ via: 'another-missing' }), initial, profiles), 'a new missing path is rejected')
ok(!companionPatchSafe(changed({ via: 'pub' }), changed({ via: 'pub' }), profiles), 'unchanged public path cannot exploit unavailable-path exception')
ok(companionPatchSafe(changed({ via: 'revoked' }), changed({ via: 'revoked' }), profiles), 'a revoked path can remain blocked')
ok(!companionPatchSafe(changed({ fallback: 'direct' }), initial, profiles), 'Direct is never accepted as companion fallback')
const grouped = { ...changed({ via: 'g-own' }), groups: [{ id: 'g-own', name: 'Own', policy: 'first' as const, members: ['own', 'missing'] }] }
ok(companionPatchSafe({ ...grouped, groups: [{ ...grouped.groups[0], name: 'Renamed' }] }, grouped, profiles), 'an existing unavailable group may be renamed')
ok(!companionPatchSafe({ ...grouped, groups: [{ ...grouped.groups[0], members: ['own', 'pub'] }] }, grouped, profiles), 'adding a public group member stays forbidden')
ok(!companionPatchSafe({ ...grouped, groups: [{ ...grouped.groups[0], members: ['own', 'another-missing'] }] }, grouped, profiles), 'an unavailable group cannot acquire another missing member')
ok(companionPatchSafe({ ...grouped, groups: [] }, grouped, profiles), 'deleting the unavailable group keeps its route blocked')
console.log(`settings.check: ${n} checks`)
if (failed) process.exitCode = 1
