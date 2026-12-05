// Exercise the installed packages used by Electron archive and installer builds.
import assert from 'node:assert/strict'
import { closeSync } from 'node:fs'
import { mkdir, mkdtemp, readdir, rm, writeFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { promisify } from 'node:util'

const require = createRequire(import.meta.url)
const fromBuilder = createRequire(require.resolve('app-builder-lib'))
const asar = fromBuilder('@electron/asar')
const fromSquirrel = createRequire(fromBuilder.resolve('electron-builder-squirrel-windows'))
const fromInstaller = createRequire(fromSquirrel.resolve('electron-winstaller'))
const temp = fromInstaller('temp')
const rimraf = createRequire(fromInstaller.resolve('temp'))('rimraf')

test('ASAR creates an ordered archive with dotfiles, nested data and an ignore rule', { timeout: 20_000 }, async t => {
  const root = await mkdtemp(join(tmpdir(), 'waarp-asar-'))
  t.after(() => rm(root, { recursive: true, force: true }))
  const source = join(root, 'source')
  await mkdir(join(source, 'nested'), { recursive: true })
  for (const name of ['z.txt', 'a.txt', 'ignored.txt', '.config', join('nested', 'data.txt')]) {
    await writeFile(join(source, name), 'archive fixture')
  }

  const archive = join(root, 'app.asar')
  await asar.createPackageWithOptions(source, archive, { globOptions: { ignore: ['**/ignored.txt'] } })
  assert.deepEqual(asar.listPackage(archive).map(file => file.replaceAll('\\', '/')), [
    '/.config', '/a.txt', '/nested', '/nested/data.txt', '/z.txt'
  ])
  assert.equal(asar.extractFile(archive, join('nested', 'data.txt')).toString(), 'archive fixture')
})

test('installer temp tracking removes its files and directories with both cleanup APIs', { timeout: 20_000 }, async t => {
  const root = await mkdtemp(join(tmpdir(), 'waarp-installer-'))
  t.after(() => rm(root, { recursive: true, force: true }))
  temp.track()
  await writeFile(join(root, 'keep.txt'), 'keep')
  for (const cleanup of [() => temp.cleanup(), () => temp.cleanupSync()]) {
    const folder = temp.mkdirSync({ dir: root, prefix: 'tracked-' })
    await writeFile(join(folder, 'nested.txt'), 'fixture')
    const tracked = temp.openSync({ dir: root, prefix: 'tracked-' })
    closeSync(tracked.fd)
    assert.deepEqual(await cleanup(), { files: 1, dirs: 1 })
    assert.deepEqual(await readdir(root), ['keep.txt'])
  }
})

test('installer rimraf expands wildcards asynchronously and braces synchronously', { timeout: 20_000 }, async t => {
  const root = await mkdtemp(join(tmpdir(), 'waarp-rimraf-'))
  t.after(() => rm(root, { recursive: true, force: true }))
  for (const name of ['one.tmp', 'two.tmp', 'log-1.txt', 'log-2.txt', 'keep.txt']) {
    await writeFile(join(root, name), 'fixture')
  }
  await promisify(rimraf)(join(root, 'log-*.txt'))
  assert.deepEqual((await readdir(root)).sort(), ['keep.txt', 'one.tmp', 'two.tmp'])
  rimraf.sync(join(root, '{one,two}.tmp'))
  assert.deepEqual(await readdir(root), ['keep.txt'])
})
