// Backport nodejs/node-gyp#3396 to the version used by @electron/rebuild.
// Remove this patch when the published dependency supports tar's input API.
import { createHash, randomUUID } from 'node:crypto'
import { existsSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'

function prepareBuildTool() {
  // Production-only installs have no electron-builder or node-gyp to prepare.
  const builder = new URL('../node_modules/electron-builder/package.json', import.meta.url)
  if (!existsSync(builder)) return
  const appBuilder = createRequire(builder).resolve('app-builder-lib')
  const rebuild = createRequire(appBuilder).resolve('@electron/rebuild')
  const install = createRequire(rebuild).resolve('node-gyp/lib/install.js')
  const source = readFileSync(install, 'utf8')
  const digest = (value) => createHash('sha256').update(value).digest('hex')
  const original = 'f0a0017fec48692a8eb8922b6eaff8d12f4a4eb1af4e42f23efa3e8797dff2c3'
  const patched = 'b3904a666876007099188090706bd9ae48ce33246c69cf19f33fab2d010407ec'
  const current = digest(source)
  if (current === patched) return
  if (current !== original) throw new Error('node-gyp changed. Review or retire the tar 8 backport before packaging.')

  const migrated = source.replace('              tar.extract({\n', '              (source) => tar.extract({\n                input: source,\n')
  if (digest(migrated) !== patched) throw new Error('Unexpected node-gyp patch result')
  const temporary = install + '.' + randomUUID() + '.tmp'
  try {
    writeFileSync(temporary, migrated, { flag: 'wx' })
    renameSync(temporary, install)
  } finally {
    rmSync(temporary, { force: true })
  }
}
prepareBuildTool()
