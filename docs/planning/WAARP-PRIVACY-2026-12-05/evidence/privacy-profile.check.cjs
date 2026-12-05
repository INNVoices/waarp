// From a Waarp checkout after npm ci: node path/to/privacy-profile.check.cjs
// Synthetic keys exist only in this process. No remote peer, output config, or connection.
const { generateKeyPairSync, randomBytes } = require('node:crypto')
const { mkdtempSync, readFileSync, rmSync } = require('node:fs')
const { createRequire } = require('node:module')
const { tmpdir } = require('node:os')
const { join } = require('node:path')
const root = process.cwd()
const esbuild = createRequire(join(root, 'package.json'))('esbuild')
const temp = mkdtempSync(join(tmpdir(), 'waarp-personal-fixture-'))
const verdicts = {}
function privateMaterial(host, client) {
  function raw(key, field) {
    return Buffer.from(key.export({ format: 'jwk' })[field], 'base64url').toString('base64')
  }
  const clientKey = raw(generateKeyPairSync('x25519').privateKey, 'd')
  const peerKey = raw(generateKeyPairSync('x25519').publicKey, 'x')
  const psk = randomBytes(32).toString('base64')
  const config = ['[Interface]', 'PrivateKey = ' + clientKey, 'Address = ' + client,
    '[Peer]', 'PublicKey = ' + peerKey, 'PresharedKey = ' + psk,
    'Endpoint = ' + host + ':51820', 'AllowedIPs = 0.0.0.0/0'].join('\n')
  return { host, clientKey, peerKey, psk, config }
}
async function main() {
  await esbuild.build({ absWorkingDir: root, entryPoints: ['src/main/awg.ts', 'src/main/store-core.ts', 'src/main/runtime-pool.ts'],
    bundle: true, platform: 'node', outdir: temp, outExtension: { '.js': '.cjs' } })
  const { parseConf, buildRuntime, planSlots, usedProfiles } = require(join(temp, 'awg.cjs'))
  const { runtimePreload } = require(join(temp, 'runtime-pool.cjs'))
  const { DEFAULTS } = require(join(temp, 'store-core.cjs'))
  const a = privateMaterial('192.0.2.7', '10.0.0.7/32')
  const b = privateMaterial('198.51.100.9', '10.0.0.9/32')
  const profiles = [parseConf(a.config, 'A'), parseConf(b.config, 'B')]
  const keys = [a,b].flatMap(p => [p.clientKey, p.peerKey, p.psk])
  verdicts.independent_credentials = new Set(keys).size === keys.length
  const compile = profile => {
    const settings = { ...DEFAULTS, rest: profile.id }
    return buildRuntime(profiles, settings, { api: { port: 1, secret: 'fixture' },
      selectors: true, slots: planSlots(settings) }).cfg
  }
  for (const [i, sample, other, label] of [[0, a, b, 'a'], [1, b, a, 'b']]) {
    const cfg = compile(profiles[i])
    const ep = cfg.endpoints[0]
    const peer = ep?.peers?.[0]
    const encoded = JSON.stringify(cfg)
    verdicts[label + '_one_selected_endpoint'] = cfg.endpoints.length === 1 && ep?.tag === 'p-' + profiles[i].id
    verdicts[label + '_uses_client_private_peer_public_and_psk'] = ep?.private_key === sample.clientKey &&
      peer?.address === sample.host && peer?.public_key === sample.peerKey && peer?.pre_shared_key === sample.psk
    verdicts[label + '_excludes_other_material'] = [other.host, other.clientKey, other.peerKey, other.psk].every(v => !encoded.includes(v))
    verdicts[label + '_same_import_same_config'] = encoded === JSON.stringify(compile(profiles[i]))
  }
  // Engine.startNow uses a bounded warm pool. Two eligible private profiles in
  // the same local library can both be present in its working configuration.
  const settings = { ...DEFAULTS, rest: profiles[0].id }
  function compileWarm(library) {
    const required = usedProfiles(settings, library).map(p => p.id)
    const preload = runtimePreload(library, settings, required)
    return buildRuntime(library, settings, { api: { port: 1, secret: 'fixture' },
      selectors: true, slots: planSlots(settings), preload, preloadGroups: true }).cfg
  }
  const warm = compileWarm(profiles)
  const bPeer = warm.endpoints.find(ep => ep.tag === 'p-' + profiles[1].id)
  verdicts.same_library_warm_pool_includes_second_eligible_endpoint = warm.endpoints.length === 2 &&
    bPeer?.private_key === b.clientKey && bPeer?.peers?.[0]?.pre_shared_key === b.psk
  const standalone = JSON.stringify(compileWarm([profiles[0]]))
  verdicts.separate_library_does_not_acquire_second_profile = standalone.includes(a.psk) &&
    [b.host, b.clientKey, b.peerKey, b.psk].every(v => !standalone.includes(v))
  const source = readFileSync(join(root, 'src/main/awg.ts'), 'utf8')
  const bundle = readFileSync(join(temp, 'awg.cjs'), 'utf8')
  verdicts.fresh_credentials_absent_from_compiler_source = keys.every(k => !source.includes(k))
  verdicts.fresh_credentials_absent_from_bundled_compiler = keys.every(k => !bundle.includes(k))
  if (Object.values(verdicts).some(v => !v)) process.exitCode = 1
  console.log(JSON.stringify(verdicts, null, 2))
}
main().catch(() => {
  process.exitCode = 1
  console.error('Profile fixture failed to run. Secret-containing inputs and runtime config withheld.')
}).finally(() => rmSync(temp, { recursive: true, force: true }))
