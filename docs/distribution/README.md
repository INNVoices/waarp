# Distribution configuration

This directory contains optional installation helpers for the published Waarp previews. [User installation guide](../INSTALL.md).

For directory descriptions, platform licenses, icons and the public test, see [Waarp preview information for editors](preview-listing.md).

## Files and status

| File | Purpose | Verification status |
| --- | --- | --- |
| [obtainium.json](obtainium.json) | Importable Android preview configuration; top-level `apps` array | JSON structure, current GitHub release selection and all three ABI filenames checked against Obtainium v1.7.4 source |
| [obtainium-link.txt](obtainium-link.txt) | The same entry encoded as an `obtainium://app/` link for the project website | Decodes to the exact entry in `obtainium.json` |
| [waarp-preview.json](waarp-preview.json) | Project-hosted Scoop manifest for the Windows 1.0.0 preview | Real bucket upgrade from 0.4.1-rc.5, retained encrypted profile and clean uninstall on Windows Server 2025. [Scoop job](https://github.com/INNVoices/waarp/actions/runs/47442454782/job/145423405751) |
| [WinGet portable manifest](winget/INNVoices.Waarp.Preview/1.0.0) | Project-hosted WinGet candidate for the same public preview | Both manifests validated. The newer local install replaced the previous portable under one registration and the recovered profile survived uninstall. [WinGet job](https://github.com/INNVoices/waarp/actions/runs/47442938748/job/145425092499) |

The Obtainium entry has been checked against its source and GitHub release metadata. Windows testing covers the project-hosted candidates. External catalog inclusion is tracked separately.

## Obtainium configuration

The file uses Obtainium's supported `{"apps": [...]}` import envelope. Each entry's `additionalSettings` is a JSON **string**, as expected by `App.fromJson`, rather than a nested object.

The entry tracks `local.waarp.android.debug`. `allowIdChange` remains false. It does not move an installation to `local.waarp.android`, sign an APK or replace a signing key.

The non-default release settings have specific purposes:

- `includePrereleases: true` includes the published preview channel.
- `includeDrafts: false` excludes unpublished releases.
- `fallbackToOlderReleases: true` continues searching when a newer release has no eligible APK.
- `sortMethodChoice: "date"` selects by publication date, not by sorting mixed platform version strings.
- `verifyLatestTag: false` avoids relying on GitHub's stable-only `/releases/latest` selection.
- `apkFilterRegEx` accepts only filenames in the Waarp Android debug family and the three distributed ABIs.
- `autoApkFilterByArch: true` delegates ABI choice to Obtainium using the Android device's supported ABI list.
- ZIP/tarball inclusion and tracking-only mode are disabled.

On **2026-11-22 at 18:55:24 UTC**, applying the unchanged release/date/filename filters to live GitHub metadata selected **`preview-2026-11-22-r2`**, with exactly one debug APK for each of `arm64-v8a`, `armeabi-v7a` and `x86_64`. The unpublished `preview-2026-11-22` draft was excluded. The configuration and ABI/package identity are unchanged. The new APK certificates differ from r5 for every ABI, so Obtainium can select the download but cannot install it as an in-place r5 update. [Certificate evidence and instructions](../RELEASES.md#android-r5-update-compatibility).

Historically, at the check on **20 November 2026**, the newest public release was Windows-only `preview-2026-11-18-r6`. It had no matching APK. The next matching release was `preview-2026-11-18-r5`, with exactly one file for each of `arm64-v8a`, `armeabi-v7a` and `x86_64`.

This was verified by applying the source's release exclusion, date ordering and filename-selection conditions to the live GitHub release metadata. It was not a Flutter runtime or Android device test. Importing still requires the user's confirmation, and installation uses Android's normal installation approval.

### Website link

Read the single app entry from `obtainium.json`, serialize it without indentation, and encode it:

```js
const app = configuration.apps[0];
const href = 'obtainium://app/' + encodeURIComponent(JSON.stringify(app));
```

The checked result is in `obtainium-link.txt`. Present it as **Import Android preview into Obtainium** with a nearby link to [manual setup](../INSTALL.md#obtainium). A custom URI requires Obtainium to be installed and a browser that hands the URI to Android. It is not a silent installation.

GitHub Markdown may not retain a custom-protocol link. The README should link to the installation guide instead. The project website can use the direct URI and keep the file/manual fallback available.

### Updating this configuration

1. Recheck the public release assets and package identity.
2. Keep the debug and production update channels separate. Switching from a debug package to production requires an explicit migration plan and the correct production signing identity.
3. Change the APK filename filter only when the distributed filenames change; retain the ABI and package distinctions.
4. Regenerate `obtainium-link.txt` from the JSON entry and update the website link in the same change.
5. Check selection against a newer release without Android assets as well as a release that contains all supported APKs.
6. Test import, installation and an update on Android before describing the integration as device-verified.

### Upstream references

- [Obtainium v1.7.4 release](https://github.com/ImranR98/Obtainium/releases/tag/v1.7.4)
- [GitHub release filtering and fallback](https://github.com/ImranR98/Obtainium/blob/v1.7.4/lib/app_sources/github.dart)
- [App JSON fields](https://github.com/ImranR98/Obtainium/blob/v1.7.4/lib/models/app.dart)
- [File import envelopes](https://github.com/ImranR98/Obtainium/blob/v1.7.4/lib/providers/apps_provider_import_export.dart)
- [Deep-link confirmation and import](https://github.com/ImranR98/Obtainium/blob/v1.7.4/lib/pages/home.dart)
- [APK filename and ABI filtering](https://github.com/ImranR98/Obtainium/blob/v1.7.4/lib/services/apk_filter_service.dart)
- [Official deep-link documentation](https://wiki.obtainium.imranr.dev/deep_links/)

## Windows preview installation

[Windows package manager instructions](winget/README.md) cover the project-hosted Scoop URL and local WinGet manifests. The Windows x64 EXE is the unsigned `1.0.0` public preview from `preview-2026-11-22-r2`. The pinned SHA-256 binds the package to that release. Future release manifests require an explicit version, asset and digest update.

The Scoop test installed the original 0.4.1-rc.5 package with its Start menu shortcut, upgraded through a private two-revision bucket and uninstalled 1.0.0. The WinGet test installed the corresponding two versions using local portable manifests, checked their registered per-user identity and uninstalled the newer version. On both Windows Server 2025 runners, the app recovered the same synthetic profile and settings under `%APPDATA%/Waarp/waarp.json`. The VPN stayed off. Uninstall preserved the encrypted store byte for byte. [Scoop evidence](https://github.com/INNVoices/waarp/actions/runs/47442454782/job/145423405751) · [WinGet evidence](https://github.com/INNVoices/waarp/actions/runs/47442938748/job/145425092499)

The Windows application code uses Apache-2.0. Bundled components retain their own [third-party notices](../../THIRD_PARTY_NOTICES.md). The [Scoop Versions request form](https://github.com/ScoopInstaller/Versions/blob/master/.github/ISSUE_TEMPLATE/package-request.yml) requires an existing corresponding package in an original bucket. The [Extras form](https://github.com/ScoopInstaller/Extras/blob/master/.github/ISSUE_TEMPLATE/package-request.yml) requires a stable version. The project hosts its own preview manifest.

## Download evidence

The installation guide and manifest use version-specific URLs and the `digest` fields from the [1.0.0 preview release API response](https://api.github.com/repos/INNVoices/waarp/releases/tags/preview-2026-11-22-r2). The [release record](../RELEASES.md#published-preview-2026-11-22-r2) binds the publication to its source, checks and exact assets.

All 12 public assets were downloaded anonymously in full on 22 November 2026 at 18:51:59 UTC; measured sizes/SHA-256 matched GitHub metadata, and both checksum manifests matched all four binaries. That publication check verified the downloaded bytes. The later Windows package-manager runs are linked above.

## Search discovery

The Russian and English project pages have canonical URLs, reciprocal language links, social-preview metadata and a [sitemap](https://innvoices.github.io/waarp/sitemap.xml).

An [IndexNow](https://www.indexnow.org/documentation) verification file is served at `https://innvoices.github.io/waarp/76d937ea3bb5ebef15b2970b6e029ba6.txt`. This public key is limited to the `/waarp/` path through `keyLocation`. It is not a GitHub credential.

After the updated pages and key are publicly deployed, notify the IndexNow global endpoint with this JSON body:

```json
{
  "host": "innvoices.github.io",
  "key": "76d937ea3bb5ebef15b2970b6e029ba6",
  "keyLocation": "https://innvoices.github.io/waarp/76d937ea3bb5ebef15b2970b6e029ba6.txt",
  "urlList": [
    "https://innvoices.github.io/waarp/",
    "https://innvoices.github.io/waarp/en/"
  ]
}
```

Send it once using `POST https://api.indexnow.org/indexnow` and `Content-Type: application/json; charset=utf-8`. Submit again only when the relevant pages change. Check that the key URL returns the exact key before submitting. A successful notification means receipt by the service; it does not guarantee crawling, indexing, search position or visits. See the [official response-code guide](https://www.bing.com/indexnow/getstarted).
