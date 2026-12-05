import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { CATALOG_SHA256, parseSecurityCatalog, type SecurityCatalog } from '../shared/device-security-catalog'

export function verifySecurityCatalog(bytes: Buffer): SecurityCatalog | null {
  if (bytes.length > 262144 || createHash('sha256').update(bytes).digest('hex') !== CATALOG_SHA256) return null
  return parseSecurityCatalog(bytes.toString('utf8'))
}

/** Only the local, pinned release asset. No fetching, cache fallback or installed-app queries. */
export function loadSecurityCatalog(base: string, packaged: boolean): SecurityCatalog | null {
  try {
    const path = packaged ? join(base, 'device-security', 'catalog.tsv') : join(base, 'src', 'shared', 'device-security', 'catalog.tsv')
    return verifySecurityCatalog(readFileSync(path))
  } catch { return null }
}
