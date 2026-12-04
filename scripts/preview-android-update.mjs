import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { createReadStream } from 'node:fs'
import { join } from 'node:path'

const apkName = /^waarp-android-[\w.+-]+-(arm64-v8a|armeabi-v7a|x86_64)-debug\.apk$/
const abis = ['arm64-v8a', 'armeabi-v7a', 'x86_64']

export function previousAndroidPreview(releases, currentTag) {
  return releases.filter(release => release.prerelease && !release.draft && release.published_at &&
    release.tag_name !== currentTag && /^preview-[\w-]+$/.test(release.tag_name) &&
    release.assets.some(asset => asset.name.endsWith('.apk')))
    .sort((a, b) => b.published_at.localeCompare(a.published_at) || b.id - a.id)[0]
}

export async function apkIdentity(path, asset, tools) {
  const hash = createHash('sha256')
  for await (const chunk of createReadStream(path)) hash.update(chunk)
  assert.equal(`sha256:${hash.digest('hex')}`, asset.digest, `Downloaded APK digest differs: ${asset.name}`)
  const run = (tool, args) => execFileSync(join(tools, tool), args, {encoding: 'utf8', maxBuffer: 8 * 1024 * 1024})
  const signing = run('apksigner', ['verify', '--verbose', '--print-certs', path])
  assert.match(signing, /^Number of signers: 1\s*$/m)
  const certificate = signing.match(/^Signer #1 certificate SHA-256 digest: ([a-f0-9]{64})\s*$/m)?.[1]
  assert(certificate, 'Missing verified Android signing certificate')
  const manifest = run('aapt', ['dump', 'badging', path])
  const packageInfo = manifest.match(/^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'/m)
  assert(packageInfo, 'Missing Android package/version identity')
  const abi = manifest.match(/^native-code: '([^']+)'\s*$/m)?.[1]
  assert.equal(abi, apkName.exec(asset.name)?.[1], 'APK ABI does not match its asset name')
  assert(abis.includes(abi))
  assert.match(manifest, /^application-debuggable\s*$/m)
  const versionCode = Number(packageInfo[2])
  assert(Number.isSafeInteger(versionCode) && versionCode > 0)
  return { packageId: packageInfo[1], versionCode, versionName: packageInfo[3], certificate, abi }
}

export async function previewIdentity(assets, readIdentity) {
  const files = assets.filter(asset => asset.name.endsWith('.apk'))
  assert.deepEqual(files.map(asset => apkName.exec(asset.name)?.[1]).sort(), abis,
    'Expected one installable Android debug APK for each supported ABI')
  let identity
  for (const asset of files) {
    const { abi, ...info } = await readIdentity(asset)
    assert.equal(abi, apkName.exec(asset.name)[1])
    if (identity) assert.deepEqual(info, identity, 'Android preview APK identities disagree across ABIs')
    identity = info
  }
  return identity
}

export function androidUpdateBody(body, previous, candidate) {
  const header = '<!-- waarp-android-update -->'
  const end = '<!-- /waarp-android-update -->'
  let note = '**Android — первая установка.** Это первый опубликованный Android preview в этом канале.'
  if (previous) {
    const old = previous.identity
    const reasons = []
    if (candidate.packageId !== old.packageId) reasons.push('другой package ID')
    if (candidate.certificate !== old.certificate) reasons.push('другой сертификат подписи')
    if (candidate.versionCode < old.versionCode) reasons.push(`versionCode ${candidate.versionCode} ниже прежнего ${old.versionCode}`)
    const from = `\`${previous.tag}\``
    if (reasons.length) {
      note = `**Android — только новая установка (fresh install only).** Совместимость обновления с ${from} не подтверждена: ${reasons.join(', ')}. Сохраните установленное приложение и его данные. Попробовать этот APK можно на совместимом устройстве без прежней установки.`
    } else if (candidate.versionCode === old.versionCode) {
      note = `**Android — прежний versionCode ${old.versionCode}.** Package ID и сертификат совпадают с ${from}. Этот файл не объявляется более новой версией для автоматического обновления. Android допускает переустановку с тем же номером поверх приложения; сохранение данных для этой пары сборок отдельно не проверялось.`
    } else {
      note = `**Android — идентификаторы совместимы с обновлением поверх ${from}.** У всех трёх APK совпадают package ID и сертификат, versionCode повышен с ${old.versionCode} до ${candidate.versionCode}. Это проверка файлов; переход между этими сборками на устройстве отдельно не проверялся.`
    }
  }
  const separator = '\n' + end + '\n\n'
  const existing = body.startsWith(header + '\n') ? body.indexOf(separator) : -1
  if (existing !== -1) body = body.slice(existing + separator.length)
  return `${header}\n${note}\n${end}\n\n${body}`
}
