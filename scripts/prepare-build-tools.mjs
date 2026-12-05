// The pinned build tools still call earlier tar and glob APIs.
// Verify both source digests so an upstream change requires an explicit review.
import { createHash, randomUUID } from 'node:crypto'
import { existsSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { join, dirname } from 'node:path'

const digest = source => createHash('sha256').update(source).digest('hex')

function applyBackport(file, name, original, patched, migrate) {
  const source = readFileSync(file, 'utf8')
  const current = digest(source)
  if (current === patched) return
  if (current !== original) throw new Error(`${name} changed. Review or retire its packaging backport.`)
  const migrated = migrate(source)
  if (digest(migrated) !== patched) throw new Error(`Unexpected ${name} backport result: ${digest(migrated)}`)

  const temporary = file + '.' + randomUUID() + '.tmp'
  try {
    writeFileSync(temporary, migrated, { flag: 'wx' })
    renameSync(temporary, file)
  } finally {
    rmSync(temporary, { force: true })
  }
}

function prepareBuildTools() {
  // There are no packaging tools in a production-only npm install.
  const builder = new URL('../node_modules/electron-builder/package.json', import.meta.url)
  if (!existsSync(builder)) return
  const appBuilder = createRequire(createRequire(builder).resolve('app-builder-lib'))
  const rebuild = createRequire(appBuilder.resolve('@electron/rebuild'))
  // Backport nodejs/node-gyp#3396 for the streaming tar input.
  applyBackport(rebuild.resolve('node-gyp/lib/install.js'), 'node-gyp',
    'f0a0017fec48692a8eb8922b6eaff8d12f4a4eb1af4e42f23efa3e8797dff2c3',
    'b3904a666876007099188090706bd9ae48ce33246c69cf19f33fab2d010407ec',
    source => source.replace('              tar.extract({\n', '              (source) => tar.extract({\n                input: source,\n'))

  // ASAR 3 packages a directory with a callback glob. Keep its existing sorting
  // and the Windows-native paths accepted by the maintained ASAR crawler.
  const crawler = join(dirname(appBuilder.resolve('@electron/asar')), 'crawlfs.js')
  applyBackport(crawler, '@electron/asar crawler', 'd12dc17a359baebd2f35a7057e1af4dbc15779a478aa6a767afee77027f2aa5e', 'e1b1bfdc6d18a969fcf26184bc0da2e87c4a05b194b51c564eb74e4950d5697f',
    source => source.replace('const util_1 = require("util");\n', '')
      .replace('const glob = (0, util_1.promisify)(glob_1.glob);\n', '')
      .replace('const crawled = await glob(dir, options);',
        'const crawled = await (0, glob_1.glob)(dir, { windowsPathsNoEscape: process.platform === "win32", ...options });\n' +
        '    if (!options.nosort) crawled.sort((a, b) => a.localeCompare(b, "en"));'))

  // temp supplies literal tracked paths, and rimraf 2 also accepts magic paths.
  // Leave rimraf's literal-first deletion, retries and callback API intact.
  const squirrel = createRequire(appBuilder.resolve('electron-builder-squirrel-windows'))
  const winstaller = createRequire(squirrel.resolve('electron-winstaller'))
  const temp = createRequire(winstaller.resolve('temp'))
  applyBackport(temp.resolve('rimraf'), 'rimraf', '4a30896f41d473914b98aeb99d2d7a2c6c3722ac0e87e2532adca188628bef84', '1126f2373d11db39a2ad5f042ff30886144d5d49f301abde6eec561834d1669c',
    source => source.replace('options.glob = options.glob || defaultGlobOpts',
      'options.glob = Object.assign({ windowsPathsNoEscape: isWindows }, options.glob || defaultGlobOpts)')
      .replaceAll('glob.hasMagic(p)', 'glob.hasMagic(p, { magicalBraces: true, windowsPathsNoEscape: isWindows, nonegate: true, nocomment: true })')
      .replace('glob(p, options.glob, afterGlob)',
        'glob.glob(p, options.glob).then(matches => afterGlob(null, matches), afterGlob)')
      .replace('glob.sync(p, options.glob)', 'glob.globSync(p, options.glob)'))
}

prepareBuildTools()
