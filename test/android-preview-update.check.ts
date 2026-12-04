import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
// @ts-expect-error Import the release workflow's JavaScript implementation.
import { androidUpdateBody, previewIdentity, previousAndroidPreview } from '../scripts/preview-android-update.mjs'

type Asset = { name: string }
const { release: r5 } = JSON.parse(readFileSync(
  'docs/planning/WAARP-NEXT-2026-11-18/evidence/928c9a8/release-verification.json', 'utf8'))
const r2 = { ...r5, tag_name: 'preview-2026-11-22-r2', published_at: '2026-11-22T18:50:34Z' }
const windowsOnly = { ...r5, tag_name: 'preview-2026-11-18-r6', published_at: '2026-11-18T16:54:52Z', assets: [{name: 'Waarp.exe'}] }
const draft = { ...r2, tag_name: 'preview-2026-11-22', draft: true, published_at: null }
const current = 'preview-2026-12-05'
const releases = [windowsOnly, r5, draft, r2, { ...r2, tag_name: current }]
assert.equal(previousAndroidPreview(releases, current), r2)
assert.equal(previousAndroidPreview(releases.slice(0, 3), current), r5)
assert.equal(previousAndroidPreview([windowsOnly, draft], current), undefined)

// Public r5 and r2 certs read from the SHA-256-bound APKs with Android SDK 35.0.0.
const old = { packageId: 'local.waarp.android.debug', versionCode: 6, versionName: '0.5.0-rc.5-debug',
  certificate: '6513debecda587bf78fc416ea896ceb3c95fe8a5e0657f2e808f9a1857958200' }
const next = { packageId: old.packageId, versionCode: 7, versionName: '1.0.0-debug',
  certificate: '74a139ad12cc17d68ec355b16dbe97497adde5ad557d11681ead44bc494ff202' }
const prior = { tag: r5.tag_name, identity: old }
const body = 'Operator release notes.'
const note = androidUpdateBody(body, prior, next)
assert.match(note, /fresh install only/)
assert.match(note, /другой сертификат подписи/)
assert.match(note, /Сохраните установленное приложение и его данные/)
assert.match(note, /preview-2026-11-18-r5/)
assert.equal(androidUpdateBody(note, prior, next), note)
const eligible = androidUpdateBody(note, prior, { ...next, certificate: old.certificate })
assert.match(eligible, /совместимы с обновлением/)
assert.match(eligible, /с 6 до 7/)
assert(eligible.endsWith(body) && !eligible.includes('fresh install only'))
assert.match(androidUpdateBody(body, prior, { ...old, versionCode: 5 }), /versionCode 5 ниже прежнего 6/)
const reinstall = androidUpdateBody(body, prior, old)
assert.match(reinstall, /прежний versionCode 6/)
assert.match(reinstall, /допускает переустановку/)
assert(!reinstall.includes('fresh install only'))
assert.match(androidUpdateBody(body, prior, { ...old, packageId: 'local.waarp.android', versionCode: 7 }), /другой package ID/)
assert.match(androidUpdateBody(body, undefined, next), /первая установка/)

async function checkAbis() {
  const files: Asset[] = r5.assets.filter((a: Asset) => a.name.endsWith('.apk'))
  const identity = (asset: Asset) => ({ ...old, abi: /-(arm64-v8a|armeabi-v7a|x86_64)-debug\.apk$/.exec(asset.name)![1] })
  assert.deepEqual(await previewIdentity(r5.assets, identity), old)
  await assert.rejects(previewIdentity(files.slice(1), identity), /each supported ABI/)
  await assert.rejects(previewIdentity([files[0], files[0], files[2]], identity), /each supported ABI/)
  await assert.rejects(previewIdentity(files, (asset: Asset) => asset === files[0]
    ? { ...identity(asset), certificate: next.certificate } : identity(asset)), /identities disagree/)
}
checkAbis().then(() => console.log('Android preview identities, predecessor selection and update notes passed.'))
