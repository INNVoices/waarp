// Exercise the two build consumers: electron-builder uses tar files, while
// node-gyp streams downloaded headers through its SHA-256 check.
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { promisify } from 'node:util'

const require = createRequire(import.meta.url)
const fromAppBuilder = createRequire(require.resolve('app-builder-lib'))
const tar = fromAppBuilder('tar')
const fromRebuild = createRequire(fromAppBuilder.resolve('@electron/rebuild'))
const nodeGyp = fromRebuild.resolve('node-gyp/bin/node-gyp.js')
const run = promisify(execFile)
const hash = data => createHash('sha256').update(data).digest('hex')

test('builder tar files and node-gyp HTTP header installation preserve bytes and enforce checksums', async t => {
  const root = await mkdtemp(join(tmpdir(), 'waarp-build-tar-'))
  t.after(() => rm(root, { recursive: true, force: true }))

  const version = '22.0.0'
  const archiveName = 'node-v' + version + '-headers.tar.gz'
  const file = join(root, archiveName)
  const header = '#define WAARP_BUILD_TEST 1\n'
  const source = join(root, 'source')
  await mkdir(join(source, 'include', 'node'), { recursive: true })
  await writeFile(join(source, 'include', 'node', 'example.h'), header)
  await writeFile(join(source, 'ignored.txt'), 'not a header')
  await tar.create({ file, cwd: source, gzip: true, portable: true, prefix: 'node-v' + version }, ['include', 'ignored.txt'])

  const unpacked = join(root, 'builder-unpacked')
  await mkdir(unpacked)
  await tar.extract({ file, cwd: unpacked, strip: 1 })
  assert.equal(await readFile(join(unpacked, 'include', 'node', 'example.h'), 'utf8'), header)

  const archive = await readFile(file)
  const winLib = Buffer.from('node-gyp test library')
  const libName = 'win-x64/node.lib'
  let expected = hash(archive)
  const server = createServer((request, response) => {
    const prefix = '/v' + version + '/'
    switch (request.url) {
      case prefix + archiveName:
        response.end(archive)
        break
      case prefix + libName:
        response.end(winLib)
        break
      case prefix + 'SHASUMS256.txt':
        response.end(expected + '  ' + archiveName + '\n' + hash(winLib) + '  ' + libName + '\n')
        break
      default: response.writeHead(404).end()
    }
  })
  await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve))
  t.after(() => new Promise(resolve => server.close(resolve)))
  const dist = 'http://127.0.0.1:' + server.address().port
  const install = devDir => run(process.execPath, [
    nodeGyp, 'install', '--target=' + version, '--arch=x64', '--dist-url=' + dist, '--devdir=' + devDir
  ], { timeout: 20_000, env: { ...process.env, NO_PROXY: '127.0.0.1', no_proxy: '127.0.0.1' } })

  const good = join(root, 'good')
  await install(good)
  assert.equal(await readFile(join(good, version, 'include', 'node', 'example.h'), 'utf8'), header)
  await assert.rejects(readFile(join(good, version, 'ignored.txt')), { code: 'ENOENT' })

  expected = '0'.repeat(64)
  const bad = join(root, 'bad')
  await assert.rejects(install(bad), error => /local checksum .* not match remote/.test(error.stderr))
  await assert.rejects(readFile(join(bad, version, 'include', 'node', 'example.h')), { code: 'ENOENT' })
})
