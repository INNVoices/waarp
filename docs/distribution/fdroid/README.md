# Android Cronet source and binary comparison

Waarp’s Android engine includes Chromium through architecture-specific Go modules. Two independent Linux environments rebuilt the three Chromium libraries from source. The Ubuntu engine build used those generated modules and reproduced the complete pinned Android AAR. The build inputs, APK checks and outstanding F-Droid review items are recorded below. [Distribution task DIST-005](../../production/07-distribution-and-growth.md#dist-005).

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

On a provisioned Linux x86-64 builder, use a new checkout and start without generated `lib/`, Chromium `src/out/` or a native build cache. The command below invokes the pinned upstream build for the three supported Android ABIs. Its `build` phase leaves GN outputs intact; the upstream `package` phase deletes and regenerates its own checkout's `lib/` and `include/` directories.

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

Two independent Linux environments rebuilt all three static libraries starting from the pinned source and gitlink. On Debian x86-64, Go 1.26.10 and Ninja 1.12.1 built each target in a fresh GN output directory. Every archive byte matched the corresponding value above. The object names, order and contents, archive headers and non-object sections also matched. The five source-generated module files per ABI included the root module license and matched these complete Go checksums.

| ABI | Final Ninja step | Object members | Source-generated module checksum | Independent Ubuntu build |
| --- | ---: | ---: | --- | --- |
| arm64-v8a | 4,973 / 4,973 | 2,775 | `h1:6wIHHUvfQ91m1tHwbAtUGICGghpCjQNWTxzT+jmdcUA=` | [job 145424791168](https://github.com/INNVoices/waarp/actions/runs/47442853856/job/145424791168) |
| armeabi-v7a | 4,966 / 4,966 | 2,768 | `h1:U8CwK8mUp/zXzf7GY7DtNO0Ntyq4M0s/yAL9apLXswQ=` | [job 145424791103](https://github.com/INNVoices/waarp/actions/runs/47442853856/job/145424791103) |
| x86_64 | 4,972 / 4,972 | 2,774 | `h1:LFWejwvKDQTUyhIjVrq5Sp3oSpjOTBpQl9qU4x4HGR0=` | [job 145424790998](https://github.com/INNVoices/waarp/actions/runs/47442853856/job/145424790998) |

The separate Ubuntu workers each compiled and packaged their own target, confirmed the archive SHA-256 against the one selected by the released engine and uploaded the generated module. The three downloaded Actions ZIPs totalled 51,048,470 bytes and matched their GitHub SHA-256 values and entry CRCs. All 15 module files were byte-identical across the two hosts. The normal builder's staging operation accepted all three independently generated Debian modules in an empty Go cache against the original engine `go.sum`.

The comparator reports each candidate's SHA-256 and returns nonzero for a missing or different archive. Matching bytes establish agreement with the reference archive; retain the independent source-build log to establish how the candidate was produced. A difference calls for investigation before updating any release pin.

## Use independently generated modules in the locked engine

After the source comparison succeeds for all three ABIs, the [engine comparison workflow](../../../.github/workflows/fdroid-engine.yml) accepts that run ID from this repository. Use manual dispatch or push a verification commit to `verify/fdroid-cronet-engine/<source-run-id>`. Each module artifact includes the static library, generated CGO and purego files, `go.mod` and the module license. The workflow checks each archived comparison against the downloaded bytes, removes the tracked AAR from its disposable checkout and sends only the generated modules to the existing engine builder:

```sh
python3 scripts/android-core-build.py --cronet-source-modules /path/to/generated-modules --output out/android-core
```

The module directory contains `android_arm64/`, `android_arm/` and `android_amd64/`. The builder constructs a local Go file proxy inside its temporary workspace. Go downloads those three modules through the file proxy alone and checks both module and go.mod sums against the unchanged engine go.sum. The builder compares the bytes in the fresh Go cache with the supplied libraries, keeps this proxy first during compilation, records the three identities in `source-built-cronet.json`, and applies its existing regression, whole-AAR, native-library and source-identity checks. These verification jobs use GitHub-hosted Ubuntu workers. Other engine and Android dependencies follow Waarp’s standard build path. The unsigned APK step then runs the existing package verifier on each ABI. The [cold engine build](https://github.com/INNVoices/waarp/actions/runs/47448337792/job/145443420196) used source artifacts from [run 47442853856](https://github.com/INNVoices/waarp/actions/runs/47442853856). On commit `f6a5fcba8c79d16bb761840ef36219e1318a3d76` the newly built AAR was 249,432,428 bytes and matched the full frozen SHA-256 `1edc7454a993ad72de084e294c16a87797a1a8d1a51a7ee2b71fec6802245eaf`.

The downloaded [workflow artifact](https://github.com/INNVoices/waarp/actions/runs/47448337792/artifacts/15900299031) was 199,255,075 bytes. Its full SHA-256 `7eb7ee0cf6556d8de6ae315b1bc30e986385c0fd3f9b0340c9eee2d741d05d6b` matched the GitHub digest and every ZIP entry passed its CRC check. The engine's 14 native and two WireGuard test groups passed with the Go race detector. The three release APKs contained the frozen native library for their ABI and passed 16 KiB alignment checks. Their package was `local.waarp.android`, version `1.0.0`, code `7`, with no signing certificate. This run precedes the three additional Chromium notices in [PR #64](https://github.com/INNVoices/waarp/pull/64).

| ABI | Unsigned release APK bytes | APK SHA-256 |
| --- | ---: | --- |
| arm64-v8a | 100,505,181 | `a604aa5ef156ff7c0eb389708cf73a6651f02a24131cc9b3ab07f19d27c10a78` |
| armeabi-v7a | 89,063,579 | `efd099b303df8b16c4e8ee934a8f325cb1aed6945c45ddc9a3e651dec5a301d3` |
| x86_64 | 105,670,372 | `b4afb64bc20a03582c7072149413b704191ecc17857142d5d5a0241c7412a0ab` |

## Verify one package with fdroidserver

Use the [ARM64 metadata template](arm64-verification.yml) as `metadata/local.waarp.android.yml` in a local fdroiddata checkout. Replace `@WAARP_COMMIT@` with the full reviewed Waarp commit to build. The recipe selects exactly one output, `*-arm64-v8a-release-unsigned.apk`, for `local.waarp.android` version `1.0.0` and version code `7`. Gradle normally emits three ABI-specific APKs with that code.

Set `WAARP_CRONET_MODULES` to the root directory containing the three verified source-generated modules. Set `WAARP_GRADLE` to the absolute path to `gradle` from the Gradle 8.13 binary distribution after checking its ZIP against `distributionSha256Sum` in [gradle-wrapper.properties](../../../android/gradle/wrapper/gradle-wrapper.properties). The template removes the retained compressed AAR and requires the installed AAR to be absent before rebuilding. The [verification runner](https://github.com/INNVoices/waarp/blob/1d21d7e4e22eebc77dd16aa518a106ccb0b5f6fb/.github/workflows/fdroid-package-proof.yml) records the full tool setup and fdroidserver command.

In the fdroiddata working directory, validate the metadata and scan the pinned checkout before starting the build. F-Droid uses the checkout to determine its source timestamp.

```sh
fdroid readmeta -W error
fdroid lint local.waarp.android
fdroid scanner -e -v local.waarp.android:7
fdroid build --stop --test --scan-binary --no-tarball --verbose local.waarp.android:7
```

On 5 December 2026 [fdroidserver 2.4.6](https://github.com/INNVoices/waarp/actions/runs/47450549702/job/145450898639) passed metadata validation, reported zero source-scan findings, and completed the ARM64 build and binary scan. The unsigned APK was 100,518,040 bytes, SHA-256 `e683c29f21567b8685f81ac3400fbcf9ce77eb74d9f69500c3f439e2d0338cef`. It was byte-for-byte identical to the [ordinary Android build from PR #64](https://github.com/INNVoices/waarp/actions/runs/47447407610/job/145440272401), including the compiler-rt, Perfetto and Protocol Buffers notices. Independent checks also confirmed the pinned native libraries and 16 KiB alignment of ZIP entries and ELF segments. [Artifact and verification results](https://github.com/INNVoices/waarp/issues/39#issuecomment-7427895045).

The [previous attempt](https://github.com/INNVoices/waarp/actions/runs/47448703587/job/145444662259) stopped when Maven Central returned HTTP 429. The successful run used the standard read-only Gradle dependency cache with build-output caching disabled.

## F-Droid inclusion and remaining review

The pinned [toolchain bootstrap](https://github.com/SagerNet/naiveproxy/blob/7c64cae24cd7bae18d9c603fdddc73b623c04462/src/get-clang.sh) downloads Chromium Clang and its Android runtime (`llvmorg-24-init-3796-g20e97c4b-27`), GN (`150a9d6ba0aa7f407aa4feeabc5f03ce9aa7e04b`), host/target PGO profiles named in the source tree, and Android NDK **r24** for Chromium. It also builds the host sysroot from the signed Debian snapshot `20250129T203412Z`. The separate upstream CGO smoke build uses NDK r28, and Waarp's gomobile recipe pins NDK `28.2.13676358`. The toolchain bootstrap performs network downloads during the build. A controlled recipe needs authenticated, staged inputs and a documented set of build tools accepted by F-Droid. A source revision alone does not authenticate those downloaded bytes.

The Android native build graph includes compiler-rt, Perfetto and the C++ Protocol Buffers implementation. The original Android r2 APKs omit their full license texts. The [supplemental notices with exact Chromium source references](https://github.com/INNVoices/waarp/tree/cf36188c2539c6aad11346831b1017600570d2da/android/app/src/main/assets/licenses/cronet-chromium) and [packaging fix](https://github.com/INNVoices/waarp/pull/64) address those three components. Review of attribution for the rest of the Chromium build graph and of the network-fetched toolchain inputs remains open. A signed F-Droid channel also needs a signing model compatible with its intended update path. F-Droid maintainers decide inclusion under their [inclusion policy](https://f-droid.org/en/docs/Inclusion_Policy/).

On 5 December 2026 (Moscow time), fdroidserver 2.4.6 scanned a clean Git archive of Waarp `fee512725a5bd9a054dbdc7201929c3b642e895d` with zero warnings, zero errors and three informational entries. A single extended binary scan of all three published r2 debug APKs exited successfully after processing eight DEX files per APK (24 total) and checking each APK for additional signing blocks. These scans did not compile the native engine or exercise an F-Droid-built APK.

The ancestry of main at `fee512725a5bd9a054dbdc7201929c3b642e895d` starts at the [5 October 2026 root commit](https://github.com/INNVoices/waarp/commit/5d9ef8933860a622f6d11375ef62d6b74fee2400). The [first commit affecting the Android tree](https://github.com/INNVoices/waarp/commit/f92797a89ae94baf729e99f9464e34899bb80c45) was committed on 16 November at 17:14:35 UTC. This history covers fewer than three months on 5 December. Three calendar months from that Android commit would be 16 February 2027 if public development continues. F-Droid also identifies proven users, an author maintaining other F-Droid applications, and event-specific applications as possible exceptions. Download counts include test traffic; no exception or inclusion decision has been confirmed.
