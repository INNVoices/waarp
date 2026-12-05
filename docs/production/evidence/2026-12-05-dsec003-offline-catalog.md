# DSEC-003: offline catalog contract (implementation candidate, 2026-12-05)

Base: `f2e7c47636128cb00d0fd1a9312feffe76c34a51`. The bundled file is a deliberately small, non-executable set of six source-linked observations from the existing international audit (RU, BD, NO, US, JP), not a newly verified list of apps to delete. No source was re-investigated. There are **zero executable rules** in the shipped catalog. The synthetic four-rule fixture is test-only.

## Canonical format

ASCII TSV, LF only, final newline, maximum 256 KiB and 2048 records. Header `catalog<TAB>1`. Exact closed columns; unknown record types/actions, duplicate IDs, malformed dates, extra fields and invalid identities reject the whole catalog. No commands, scripts, certificate installation, route overrides or remote fetch operations.

- `observation`: id, market (ISO alpha-2 label), kind (research/compatibility/historical), label, source HTTPS URL.
- `rule`: id, platform, identity kind, identity, proof, exact build, valid-from UTC date inclusive, valid-until UTC date exclusive, action, destination, basis, source HTTPS URL, functional control evidence reference, rollback description, positive revision.
- Android identity: package plus exact verified signing certificate SHA-256; Windows: verified package identity plus certificate SHA-256, or exact executable SHA-256. The caller must provide verified OS identity, not an app name. Multi-signer/rotation chain and Windows identity collection are not implemented here; unsupported identity must produce no match.
- Build matching is intentionally exact (one tested build per rule, no inferred version interval); Android decimal version code, Windows four-component numeric version. Unknown build/signature/owner fails to match.
- Allowed actions: warn, recommend-removal, offer-profile (Android only), block-connection. Block candidates require the exact verified destination host; no wildcard, IP range, region-based trigger or unknown destination. Actual enforcement and functional proof belong to DSEC-008. The parser does not apply or remove anything.

Both loaders read the bundled local asset and compare its exact SHA-256 against the compiled pin `92e46d60b49051c96be9bcb1a7e929487043aa8ee433a7fb7843edb20b71d700`. Missing or changed bytes return unavailable; no network, no app inventory, no fallback to unauthenticated data. A release must update both pins with a reviewed catalog change. Windows extraResources and Android generated assets copy the same source; fixture excluded from production assets. Package identity/signature remain separate release gates.

## Verification status

Added common fixture and mirrored Windows offline / Android JVM regression tests for positive and negative matches, expiry, unknown version/owner, wrong signature, wrong destination, closed fields, hash mismatch and a shipped catalog with no rules. No region enters matching. Both package verifiers now compare actual bundled bytes with the reviewed source and record their SHA-256; Android also rejects an accidentally packaged synthetic fixture, with ZIP regression coverage. Full Windows and Android CI, package receipts and physical B01/B03/B06 tests remain pending. DSEC-003 is not done. No change to routing or release status.

### Preserved failed run

Windows CI [47563931829](https://github.com/INNVoices/waarp/actions/runs/47563931829), head `bc57035ef91270f127e0f048f910ae68fda48988`: TypeScript typecheck PASS; new `device-security-catalog` offline test PASS; overall offline suites 69/70, failed `relaunch.check.ts` because startup read entered the deliberately isolated pre-writer admission block (`ReferenceError: loadSecurityCatalog is not defined`). Moved the catalog read after singleton/handoff admission and initial Store construction; no test weakened. Fresh head requires complete rerun. Linux AWG and dependency audit passed on that older head, not evidence for the corrected head or Android.
