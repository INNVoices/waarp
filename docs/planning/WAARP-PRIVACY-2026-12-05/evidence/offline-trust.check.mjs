// Design-only fixture. Tests Node cryptographic primitives and illustrates version boundaries.
// No network, application code, release signing key, disk-backed secrets or real profile.
import assert from 'node:assert/strict'
import { generateKeyPairSync, sign, verify } from 'node:crypto'
import { test } from 'node:test'

const publisher = generateKeyPairSync('ed25519')
const unrelated = generateKeyPairSync('ed25519')
const encode = value => Buffer.from(JSON.stringify(value), 'utf8')
const packageFor = (revision, action) => encode({
  format: 'waarp-test-catalog/v1', revision, action, domain: 'telemetry.example.invalid'
})
const previous = packageFor(1, 'explain')
const current = packageFor(2, 'explain')
const signed = bytes => sign(null, bytes, publisher.privateKey)

test('public verification key authenticates the shipped bytes offline', () => {
  assert.ok(verify(null, current, publisher.publicKey, signed(current)))
})

test('changing an instruction invalidates the original signature', () => {
  assert.equal(verify(null, packageFor(2, 'filter'), publisher.publicKey, signed(current)), false)
})

test('a valid signature from another publisher is rejected under the pinned key', () => {
  const otherSignature = sign(null, current, unrelated.privateKey)
  assert.equal(verify(null, current, publisher.publicKey, otherSignature), false)
})

test('an old signed release remains authentic; a saved highest revision distinguishes it', () => {
  assert.ok(verify(null, previous, publisher.publicKey, signed(previous)))
  const savedHighestRevision = JSON.parse(current).revision
  assert.ok(JSON.parse(previous).revision < savedHighestRevision)
})

test('different payloads can both have valid signatures at the same revision', () => {
  const conflicting = packageFor(2, 'filter')
  assert.equal(JSON.parse(current).revision, JSON.parse(conflicting).revision)
  assert.notDeepEqual(current, conflicting)
  for (const bytes of [current, conflicting]) {
    assert.ok(verify(null, bytes, publisher.publicKey, signed(bytes)))
  }
})

test('a correctly signed unsupported instruction still needs a local policy check', () => {
  const payload = packageFor(3, 'unknown-fixture-action')
  assert.ok(verify(null, payload, publisher.publicKey, signed(payload)))
  const allowedActions = new Set(['explain', 'filter'])
  assert.equal(allowedActions.has(JSON.parse(payload).action), false)
})
