// Run from a Waarp checkout after npm ci: node path/to/windows-replay.cjs
// Source snapshot only. No packet capture, device, external DNS, or tunnel.
const assert = require('node:assert/strict')
const { mkdtempSync, rmSync } = require('node:fs')
const { tmpdir } = require('node:os')
const { join, resolve } = require('node:path')
const { createRequire } = require('node:module')
const repo = process.cwd()
const esbuild = createRequire(join(repo, 'package.json'))('esbuild')
const temp = mkdtempSync(join(tmpdir(), 'waarp-policy-replay-'))

async function replay() {
  for (const name of ['awg', 'layered', 'store-core']) {
    await esbuild.build({ absWorkingDir: repo, entryPoints: ['src/main/' + name + '.ts'],
      bundle: true, platform: 'node', outfile: join(temp, name + '.cjs') })
  }
  const { buildRuntime, planSlots } = require(join(temp, 'awg.cjs'))
  const { DEFAULTS, migrate } = require(join(temp, 'store-core.cjs'))
  const { probeLayers } = require(join(temp, 'layered.cjs'))
  const exe = String.raw`C:\Fixture\browser.exe`
  const app = { id: 'browser', kind: 'app', name: 'Fixture browser', exe, on: true, via: 'personal' }
  const tunnel = { kind: 'out', id: 'personal', name: 'Fixture', host: '192.0.2.1', port: 443,
    version: 'Trojan', addedAt: 1, outbound: { type: 'trojan', server: '192.0.2.1',
      server_port: 443, password: 'fixture', tls: { enabled: true } } }
  function ran(slots, overrides, profiles, host, process, ipVersion = 4) {
    // Independent finite evaluator for these samples: public Internet address, known application, TCP/443.
    const settings = { ...DEFAULTS, routes: [app], ...overrides }
    const { cfg, files } = buildRuntime(profiles, settings, { api: { port: 1, secret: 'fixture' },
      selectors: slots, slots: slots ? planSlots(settings) : undefined })
    function matches(rule) {
      const fields = []
      if (rule.type === 'logical') fields.push(rule.mode === 'and' ? rule.rules.every(matches) : rule.rules.some(matches))
      if (rule.rule_set) fields.push(rule.rule_set.some(tag => JSON.parse(files[tag]).rules.some(matches)))
      if (rule.domain_suffix) fields.push(rule.domain_suffix.some(s => host === s || host.endsWith('.' + s)))
      if (rule.domain_regex) fields.push(rule.domain_regex.some(re => new RegExp(re).test(host)))
      if (rule.process_path) fields.push(rule.process_path.includes(process))
      if (rule.process_path_regex) fields.push(rule.process_path_regex.some(re => new RegExp(re.replace(/^\(\?i\)/, ''), 'i').test(process)))
      if (rule.ip_version) fields.push(rule.ip_version === ipVersion)
      if (rule.ip_cidr || rule.ip_is_private || rule.protocol || rule.inbound) fields.push(false)
      if (rule.network) fields.push([rule.network].flat().includes('tcp'))
      if (rule.port) fields.push([rule.port].flat().includes(443))
      const result = fields.every(Boolean)
      return rule.invert ? !result : result
    }
    const action = cfg.route.rules.find(rule => (rule.action === 'reject' || rule.outbound) && matches(rule))
    let out = action?.action === 'reject' ? 'reject' : action?.outbound ?? cfg.route.final
    out = cfg.outbounds.find(o => o.tag === out && o.type === 'selector')?.default ?? out
    const dns = cfg.dns.rules.find(rule => (rule.action === 'reject' || rule.server) && matches(rule))
    return [out, dns?.action === 'reject' ? 'reject' : dns?.server ?? cfg.dns.final]
  }
  const data = []
  const reg = 'vk.com', control = 'unlisted.example'
  function row(label, observed, expected) {
    assert.deepEqual(observed, expected, label)
    data.push({ label, observed })
  }
  for (const [key, slots] of [['active-slots', true], ['static-compiler', false]]) {
    const q = (settings, profiles, host, who = exe, family = 4) => ran(slots, settings, profiles, host, who, family)
    row(key + ' regional, selected app', q({}, [tunnel], reg), ['direct','local'])
    row(key + ' regional, missing selected profile', q({}, [], reg), ['direct','local'])
    row(key + ' same app, non-regional', q({}, [tunnel], control), ['p-personal',slots ? 'dns-personal' : 'local'])
    row(key + ' regional exception switched off', q({ ruDirect: false }, [tunnel], reg), ['p-personal',slots ? 'dns-personal' : 'local'])
    row(key + ' missing profile, non-regional', q({}, [], control), ['reject',slots ? 'reject' : 'local'])
    row(key + ' unaffected control process, non-regional', q({}, [tunnel], control, 'unrelated.exe'), ['direct','local'])
    row(key + ' regional, IPv6 route on public address', q({}, [tunnel], reg, exe, 6), ['direct','local'])
  }
  const migrated = [migrate({ routes: [app] }), migrate({ routes: [app], ruDirect: false }), migrate({ mode: 'only', profileId: 'personal', apps: [{ id: 'browser', exe, name: 'Fixture' }] })]
  row('persisted schemas: missing flag, explicit false, legacy record', migrated.map(s => s.ruDirect), [true, false, true])
  row('new settings defaults', [DEFAULTS.rest, DEFAULTS.lanDirect, DEFAULTS.ruDirect, DEFAULTS.autoConnect], ['direct', true, true, false])
  const events = []
  const fake = {
    dnsSystem: async host => { events.push(['system DNS', host]); return ['192.0.2.9'] },
    dnsDoh: async host => { events.push(['external DoH adapter', host]); return ['192.0.2.9'] },
    tcp: async (ip, port) => { events.push(['tcp', ip, port]) },
    tls: async (ip, host, port) => { events.push(['tls', ip, host, port]) },
    http: async (url, method) => { events.push([method, url]); return { status: method === 'HEAD' ? 405 : 200 } },
  }
  const host = 'private-target.example'
  const url = 'https://' + host + '/document?synthetic=1'
  const obs = await probeLayers(url, fake, 1000)
  row('manual diagnostic destination passed to adapters incl HTTP fallback', [events, obs.http.result],
    [[['system DNS',host],['external DoH adapter',host],['tcp','192.0.2.9',443],
      ['tls','192.0.2.9',host,443],['HEAD',url],['GET',url]], 'ok'])
  console.log(JSON.stringify({ environment: process.platform, node: process.version, passed: data.length, evidence: data }, null, 2))
}
replay().catch(error => { console.error(error); process.exitCode = 1 }).finally(() => rmSync(temp, { force: true, recursive: true }))
