# Android Cronet source and binary comparison

Waarp's pinned Android AAR uses an architecture-specific Go module containing a compiled Chromium archive. All three module checksums below were read from the packaged native libraries and checked against complete public module ZIPs. Rebuilding the Go engine with those same ZIPs still incorporates the published archives. A source-built Android APK acceptable to F-Droid remains open under [DIST-005](../../production/07-distribution-and-growth.md#dist-005).

## Source chain

| Input | Pinned identity |
| --- | --- |
| Waarp Android engine | [sing-box-lx `f1bac271853eaf13398ce1030c948aebc3aed2e1`](https://github.com/Leadaxe/sing-box-lx/tree/f1bac271853eaf13398ce1030c948aebc3aed2e1), Waarp patches and `with_naive_outbound` in [native-source.json](../../../android/native-source.json) |
| Cronet Go bindings and `/all` | [`095cb9e060468c80ca31d977c020dca82d101a8f`](https://github.com/SagerNet/cronet-go/commit/095cb9e060468c80ca31d977c020dca82d101a8f), generated architecture imports |
| Compiled Android modules | [`3aac4ed44c5cf0af74a6051a7335c49dffd91c37`](https://github.com/SagerNet/cronet-go/commit/3aac4ed44c5cf0af74a6051a7335c49dffd91c37), direct parent of the bindings commit. Its message identifies the build source |
| Build driver | [`73349ff2a5870631807ce5f69944f55e2f52e1b1`](https://github.com/SagerNet/cronet-go/tree/73349ff2a5870631807ce5f69944f55e2f52e1b1), direct parent of the compiled modules commit. This tree has the Go build driver and the `naiveproxy` gitlink, with no generated `lib/` tree |
| Android Chromium source | [SagerNet/naiveproxy `7c64cae24cd7bae18d9c603fdddc73b623c04462`](https://github.com/SagerNet/naiveproxy/tree/7c64cae24cd7bae18d9c603fdddc73b623c04462), [Chromium 154.0.8037.49](https://github.com/SagerNet/naiveproxy/blob/7c64cae24cd7bae18d9c603fdddc73b623c04462/CHROMIUM_VERSION) |

The [upstream workflow](https://github.com/SagerNet/cronet-go/blob/73349ff2a5870631807ce5f69944f55e2f52e1b1/.github/workflows/naive-build.yml) ran on the pinned build-driver commit. Its [Android arm64](https://github.com/SagerNet/cronet-go/actions/runs/41564048437/job/125681150068), [arm](https://github.com/SagerNet/cronet-go/actions/runs/41564048437/job/125681149957) and [amd64](https://github.com/SagerNet/cronet-go/actions/runs/41564048437/job/125681150041) jobs each report successful Build and Package steps. The driver runs Ninja's `cronet_static` target. Its [package step](https://github.com/SagerNet/cronet-go/blob/73349ff2a5870631807ce5f69944f55e2f52e1b1/cmd/build-naive/cmd_package.go) copies `obj/components/cronet/libcronet_static.a` to the module's `libcronet.a` and generates the architecture-specific CGO linker flags. Upstream optimizes its builds with caches. These CI receipts describe upstream runs.

## Compare the existing Android inputs

The reference AAR has SHA-256 `1edc7454a993ad72de084e294c16a87797a1a8d1a51a7ee2b71fec6802245eaf`. Each row identifies the entire uncompressed `libcronet.a` inside the Go module at `v0.0.0-20261103043047-3aac4ed44c5c`.

| Packaged ABI | Go suffix | GN CPU | Archive bytes | Archive SHA-256 |
| --- | --- | --- | ---: | --- |
| arm64-v8a | android_arm64 | arm64 | 70,980,790 | `b79f6b2dd686797e618644fc38d2be20a6f74a4324d22da22e2d73be1f778e4b` |
| armeabi-v7a | android_arm | arm | 85,777,100 | `045bdf499bbc704a722122e29155782a18bf9f1fd135f379d69d9fe099e850ce` |
| x86_64 | android_amd64 | x64 | 67,098,472 | `28f68f9538572e42b7870568420a855da6d2dc07648b170314fa67a85a95b904` |

From the Waarp checkout, stage the **reference inputs only** using the published Go modules. Python 3.10+ and Go are required. A mirror or an existing cache can supply the same ZIPs.

```sh
python3 scripts/android-core-restore.py
version=v0.0.0-20261103043047-3aac4ed44c5c
for arch in arm64 arm amd64; do
  go mod download "github.com/sagernet/cronet-go/lib/android_${arch}@${version}" || exit 1
done
python3 docs/distribution/fdroid/compare-cronet.py --module-cache "$(go env GOMODCACHE)"
```

The comparison script runs offline. It verifies the AAR against the existing engine pin and reads the selected Go module, version and `h1:` from each `jni/<ABI>/libbox.so`. It recomputes the Go directory hash over every module file before using the static archive as a reference. The captured values also match the engine's [go.sum](https://github.com/Leadaxe/sing-box-lx/blob/f1bac271853eaf13398ce1030c948aebc3aed2e1/go.sum).

## Build the Chromium library separately

On a provisioned Linux x86-64 builder, use a new checkout and start without generated `lib/`, Chromium `src/out/` or a native build cache. The command below invokes the pinned upstream build for the three marketed ABIs. Its `build` phase leaves GN outputs intact; the upstream `package` phase deletes and regenerates its own checkout's `lib/` and `include/` directories.

```sh
git init cronet-build
git -C cronet-build fetch --no-tags --depth=1 https://github.com/SagerNet/cronet-go.git 73349ff2a5870631807ce5f69944f55e2f52e1b1
git -C cronet-build checkout --detach 73349ff2a5870631807ce5f69944f55e2f52e1b1
git -C cronet-build submodule update --init --depth=1 naiveproxy
test "$(git -C cronet-build/naiveproxy rev-parse HEAD)" = 7c64cae24cd7bae18d9c603fdddc73b623c04462 || exit 1
(cd cronet-build && go run -mod=readonly ./cmd/build-naive --target=android/arm64,android/arm,android/amd64 build) || exit 1
python3 docs/distribution/fdroid/compare-cronet.py \
  --module-cache "$(go env GOMODCACHE)" --gn-out cronet-build/naiveproxy/src/out
```

The [source comparison workflow](../../../.github/workflows/fdroid-cronet.yml) runs the three builds on separate Linux workers. It starts through manual dispatch or a push to the dedicated `verify/fdroid-cronet-source` branch. Each worker retains its build log, generated Go module, raw static archive and comparison report, including when the bytes differ.

On 5 December 2026 (Moscow time), an independent clean Linux x86-64 build of arm64-v8a completed all 4,973 Ninja steps using the pinned source and gitlink, Go 1.26.10 and Ninja 1.12.1. Its 70,980,790-byte static archive matched the published SHA-256 above. All 2,775 object members matched in content and order. The five source-generated module files, including the root module license, matched the complete embedded checksum `h1:6wIHHUvfQ91m1tHwbAtUGICGghpCjQNWTxzT+jmdcUA=`.

The comparator reports each candidate's SHA-256 and returns nonzero for a missing or different archive. Matching bytes establish agreement with the reference archive; retain the independent source-build log to establish how the candidate was produced. A difference calls for investigation before updating any release pin.

## Use independently generated modules in the locked engine

After the source comparison succeeds for all three ABIs, the [engine comparison workflow](../../../.github/workflows/fdroid-engine.yml) accepts that run ID from this repository. Use manual dispatch or push a verification commit to `verify/fdroid-cronet-engine/<source-run-id>`. Each module artifact includes the static library, generated CGO and purego files, `go.mod` and the module license. The workflow checks each archived comparison against the downloaded bytes, removes the tracked AAR from its disposable checkout and sends only the generated modules to the existing engine builder:

```sh
python3 scripts/android-core-build.py --cronet-source-modules /path/to/generated-modules --output out/android-core
```

The module directory contains `android_arm64/`, `android_arm/` and `android_amd64/`. The builder constructs a local Go file proxy inside its temporary workspace. Go downloads those three modules through the file proxy alone and checks both module and go.mod sums against the unchanged engine go.sum. The builder compares the bytes in the fresh Go cache with the supplied libraries, keeps this proxy first during compilation, records the three identities in `source-built-cronet.json`, and applies its existing regression, whole-AAR, native-library and source-identity checks. These verification jobs use GitHub-hosted Ubuntu workers. Other engine and Android dependencies follow Waarp’s standard build path. The unsigned APK step then runs the existing package verifier on each ABI. Only successful build and verification receipts establish those outcomes.

## Inputs still needed for F-Droid

The pinned [toolchain bootstrap](https://github.com/SagerNet/naiveproxy/blob/7c64cae24cd7bae18d9c603fdddc73b623c04462/src/get-clang.sh) downloads Chromium Clang and its Android runtime (`llvmorg-24-init-3796-g20e97c4b-27`), GN (`150a9d6ba0aa7f407aa4feeabc5f03ce9aa7e04b`), host/target PGO profiles named in the source tree, and Android NDK **r24** for Chromium. It also builds the host sysroot from the signed Debian snapshot `20250129T203412Z`. The separate upstream CGO smoke build uses NDK r28, and Waarp's gomobile recipe pins NDK `28.2.13676358`. The toolchain bootstrap performs network downloads during the build. A controlled recipe needs authenticated, staged inputs and a documented set of build tools accepted by F-Droid. A source revision alone does not authenticate those downloaded bytes.

F-Droid requires FLOSS and explains which binary dependencies it accepts in its [inclusion policy](https://f-droid.org/en/docs/Inclusion_Policy/). The Go-module GPL notice covers the binding; review the Chromium/NaiveProxy and linked third-party notices against this Android revision. Waarp's Windows notices trace a different version. Keep compiled Go-module ZIPs on the comparison side only. To complete the application build, supply locally produced Android archives and generated CGO files to the engine on all three targets, rebuild the AAR and APK from allowed inputs, preserve the existing routing feature set, and verify package, licenses, signing model and runtime results. The existing engine recipe intentionally enforces release hashes and dependency identities. A candidate F-Droid integration must account for those checks before it can be submitted. F-Droid supports pinned [source libraries and prebuild steps](https://f-droid.org/en/docs/Build_Metadata_Reference/#srclibs). The development-history requirement and signing-channel decisions remain separate gates.

On 5 December 2026 (Moscow time), fdroidserver 2.4.6 scanned a clean Git archive of Waarp `fee512725a5bd9a054dbdc7201929c3b642e895d` with zero warnings, zero errors and three informational entries. A single extended binary scan of all three published r2 debug APKs exited successfully after processing eight DEX files per APK (24 total) and checking each APK for additional signing blocks. These scans did not compile the native engine or exercise an F-Droid-built APK.

The ancestry of main at `fee512725a5bd9a054dbdc7201929c3b642e895d` starts at the [5 October 2026 root commit](https://github.com/INNVoices/waarp/commit/5d9ef8933860a622f6d11375ef62d6b74fee2400). The [first commit affecting the Android tree](https://github.com/INNVoices/waarp/commit/f92797a89ae94baf729e99f9464e34899bb80c45) was committed on 16 November at 17:14:35 UTC. This history covers fewer than three months on 5 December. Three calendar months from that Android commit would be 16 February 2027 if public development continues. F-Droid also identifies proven users, an author maintaining other F-Droid applications, and event-specific applications as possible exceptions. Download counts include test traffic; no exception or inclusion decision has been confirmed.
