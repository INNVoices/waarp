// Exercises the installed binary on a new Windows CI account, with the product's default profile location.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { join, relative, resolve, isAbsolute } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { assertEncryptedStore, assertState } from '../test-portable-lifecycle.mjs'

assert.equal(process.platform, 'win32')
assert.equal(process.env.RUNNER_ENVIRONMENT, 'github-hosted')
const [phase, executable, manager] = process.argv.slice(2)
assert(['seed', 'restore'].includes(phase) && ['Scoop', 'WinGet'].includes(manager))
const stateFile = join(process.env.APPDATA, 'Waarp', 'waarp.json')
const receiptDir = resolve('out/distribution')
mkdirSync(receiptDir, { recursive: true })
const receipt = name => join(receiptDir, manager + '-' + name + '.json')
const profile = { name: 'Portable lifecycle loopback', host: '127.0.0.1', port: 9, kind: 'vless' }
const link = 'vless://00000000-0000-4000-8000-000000000007@127.0.0.1:9?type=tcp&security=none&encryption=none#' + encodeURIComponent(profile.name)
if (phase === 'seed') assert(!existsSync(stateFile), 'A new runner with an empty default app profile is required')
else assertEncryptedStore(readFileSync(stateFile, 'utf8'))
const temp = mkdtempSync(join(process.env.RUNNER_TEMP, 'waarp-manager-extraction-'))
const reservation = createServer()
await new Promise((ok, fail) => reservation.once('error', fail).listen(0, '127.0.0.1', ok))
const port = reservation.address().port
await new Promise(ok => reservation.close(ok))
const env = { ...process.env, TEMP: temp, TMP: temp }
for (const key of ['ELECTRON_RENDERER_URL', 'ELECTRON_RUN_AS_NODE', 'NODE_OPTIONS', 'PORTABLE_EXECUTABLE_FILE', 'PORTABLE_EXECUTABLE_DIR']) delete env[key]
const processHandle = spawn(executable, ['--remote-debugging-address=127.0.0.1', '--remote-debugging-port=' + port],
  { env, stdio: 'ignore' })
const exit = new Promise((ok, fail) => {
  processHandle.once('error', fail)
  processHandle.once('exit', (code, signal) => ok({ code, signal }))
})
const deadline = Date.now() + 100_000
const guard = setTimeout(() => { console.error('Installed application launch deadline exceeded'); process.exit(1) }, 105_000)
let browser
try {
  let page
  while (Date.now() < deadline && !page) {
    assert.equal(processHandle.exitCode, null, 'The installed wrapper exited before its UI opened')
    if (!browser) {
      try { browser = await chromium.connectOverCDP('http://127.0.0.1:' + port, { timeout: 1500 }) }
      catch { await delay(250); continue }
    }
    page = browser.contexts().flatMap(c => c.pages()).find(p => p.url().startsWith('file:'))
    if (!page) await delay(200)
  }
  assert(page, 'Expected the installed packaged renderer')
  const renderer = relative(temp, fileURLToPath(page.url()))
  assert(!isAbsolute(renderer) && !renderer.startsWith('..') && /[\\/]resources[\\/]app\.asar[\\/]out[\\/]renderer[\\/]index\.html$/i.test(renderer), 'Renderer must be extracted by this launch')
  await page.locator('.shell').waitFor({ timeout: 25000 })
  const snap = () => page.evaluate(() => window.api.snapshot())
  // The product publishes a recovery transition asynchronously after opening its UI.
  // Poll awaited snapshots, and keep the terminal result for the strict state check.
  const recoveryDeadline = Date.now() + 45_000
  let state = await snap()
  while (state.status.startup === 'recovering' && Date.now() < recoveryDeadline) {
    await delay(250)
    state = await snap()
  }
  const expectedId = phase === 'restore' ? JSON.parse(readFileSync(receipt('seed'), 'utf8')).profileId : undefined
  assertState(state, expectedId)
  if (phase === 'seed') {
    await page.evaluate(async text => {
      const result = await window.api.importProfile({ text })
      if (!result.ok) throw Error('The product did not accept the synthetic profile')
      const s = await window.api.snapshot()
      await window.api.settings({ tray: false, notify: false }, s.settings)
    }, link)
  }
  state = await snap()
  assert.equal(state.profiles.length, 1)
  const restored = state.profiles[0]
  for (const [key, value] of Object.entries(profile)) assert.equal(restored[key], value, key)
  assert(restored.id && typeof restored.id === 'string')
  assert.equal(state.settings.tray, false)
  assert.equal(state.settings.notify, false)
  assert.equal(state.status.phase, 'off')
  assertState(state, expectedId ?? restored.id)
  const encryption = assertEncryptedStore(readFileSync(stateFile, 'utf8'))
  // Same normal close IPC used by the title bar in both published versions.
  await page.evaluate(() => window.api.win('close')).catch(err => {
    if (!page.isClosed() && !/Target.*closed/i.test(err.message)) throw err
  })
  const ended = await exit
  assert.deepEqual(ended, { code: 0, signal: null })
  const evidence = { manager, phase, profileId: restored.id, encryption, normalExit: true, masterOff: true, store: '%APPDATA%/Waarp/waarp.json' }
  writeFileSync(receipt(phase), JSON.stringify(evidence, null, 2) + '\n')
  console.log(manager, phase, 'PASS: one encrypted loopback profile, master OFF, normal exit')
} finally {
  await browser?.close()
  clearTimeout(guard)
  if (processHandle.exitCode === null && processHandle.signalCode === null) processHandle.kill()
}
