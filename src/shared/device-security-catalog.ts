// DSEC-003: pure local catalog contract. A match is a candidate, never an OS/network action.
export type CatalogAction = 'warn' | 'recommend-removal' | 'offer-profile' | 'block-connection'
export type IdentityKind = 'android-package' | 'windows-package' | 'windows-exe'
export type CatalogIdentity = { platform: 'android' | 'windows'; kind: IdentityKind; identity: string; proof: string; build: string }
export type CatalogRule = CatalogIdentity & {
  id: string; from: string; until: string; action: CatalogAction; destination: string
  basis: string; source: string; control: string; rollback: string; revision: string
}
export type CatalogObservation = { id: string; market: string; kind: string; label: string; source: string }
export type SecurityCatalog = { observations: CatalogObservation[]; rules: CatalogRule[] }
export const CATALOG_SHA256 = '92e46d60b49051c96be9bcb1a7e929487043aa8ee433a7fb7843edb20b71d700'
const idOk = (s: string) => /^[a-z0-9][a-z0-9-]{0,63}$/.test(s)
const hashOk = (s: string) => /^[a-f0-9]{64}$/.test(s)
const nonempty = (s: string) => s.length > 0 && s.length <= 512 && s.trim() === s
const sourceOk = (s: string) => nonempty(s) && /^https:\/\/[A-Za-z0-9.-]+\/[^\s]*$/.test(s)
const decimal = (s: string) => /^(0|[1-9][0-9]{0,17})$/.test(s)
const dateOk = (s: string) => {
  if (!/^[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}$/.test(s)) return false
  const d = new Date(s + 'T00:00:00.000Z')
  return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === s
}
const domainOk = (s: string) => s.length <= 253 && /[a-z]/.test(s) &&
  s.includes('.') && s.split('.').every(p => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(p))
function identityOk(platform: string, kind: string, identity: string, proof: string, build: string): boolean {
  if (platform === 'android') return kind === 'android-package' &&
    /^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$/.test(identity) &&
    identity.length <= 255 && hashOk(proof) && decimal(build)
  if (platform !== 'windows' || !/^(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){3}$/.test(build) ||
      build.split('.').some(p => Number(p) > 65535)) return false
  return kind === 'windows-package' ? /^[A-Za-z0-9][A-Za-z0-9.-]{2,254}$/.test(identity) && hashOk(proof)
    : kind === 'windows-exe' && hashOk(identity) && proof === '-'
}
/** Closed, canonical ASCII TSV: exact header, column counts, LF, unique IDs; reject whole invalid catalog. */
export function parseSecurityCatalog(input: string): SecurityCatalog | null {
  if (input.length > 262144 || !/^[\x20-\x7e\t\n]+$/.test(input) || !input.endsWith('\n')) return null
  const lines = input.slice(0, -1).split('\n')
  if (lines.shift() !== 'catalog\t1' || lines.length > 2048) return null
  const result: SecurityCatalog = { observations: [], rules: [] }
  const ids = new Set<string>()
  for (const line of lines) {
    const f = line.split('\t')
    if (!idOk(f[1] ?? '') || ids.has(f[1])) return null
    ids.add(f[1])
    if (f[0] === 'observation' && f.length === 6) {
      const [, id, market, kind, label, source] = f
      if (!/^[A-Z]{2}$/.test(market) || !['research', 'compatibility', 'historical'].includes(kind) ||
          !nonempty(label) || !sourceOk(source)) return null
      result.observations.push({ id, market, kind, label, source })
    } else if (f[0] === 'rule' && f.length === 16) {
      const [, id, platform, kind, identity, proof, build, from, until, action, destination, basis, source, control, rollback, revision] = f
      if (!identityOk(platform, kind, identity, proof, build) || !dateOk(from) || !dateOk(until) || from >= until ||
          !['warn', 'recommend-removal', 'offer-profile', 'block-connection'].includes(action) ||
          (action === 'offer-profile' && platform !== 'android') ||
          (action === 'block-connection' ? !domainOk(destination) : destination !== '-') ||
          !nonempty(basis) || !sourceOk(source) || !nonempty(control) || !nonempty(rollback) ||
          !decimal(revision) || revision === '0') return null
      result.rules.push({ id, platform: platform as CatalogIdentity['platform'], kind: kind as IdentityKind, identity, proof, build,
        from, until, action: action as CatalogAction, destination, basis, source, control, rollback, revision })
    } else return null
  }
  return result
}
/** Caller must supply verified OS identity, current signer/hash and exact build, not a display name.
 * Region is intentionally not an input. An unknown destination cannot match a network rule. */
export function matchesCatalogRule(rule: CatalogRule, owner: CatalogIdentity | null, utcDate: string, destination?: string): boolean {
  return owner !== null && dateOk(utcDate) && utcDate >= rule.from && utcDate < rule.until &&
    owner.platform === rule.platform && owner.kind === rule.kind && owner.identity === rule.identity &&
    owner.proof === rule.proof && owner.build === rule.build &&
    (rule.action !== 'block-connection' || destination === rule.destination)
}
