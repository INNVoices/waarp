# Waarp public preview · information for editors and directories

## Directory entry

| Field | Value |
| --- | --- |
| Name and developer | Waarp · INNVoices |
| Short description | Choose a VPN or proxy connection for individual apps and domains on Windows and Android. |
| Platforms | Windows 10/11 x64 and Android 10+ |
| Cost and release | Free, open source. Version 1.0.0, public preview r2. |
| Licenses | Windows application: Apache-2.0. Android application: GPL-3.0-or-later. Bundled components have their own notices. |
| Features | Per-app routing, domain rules, direct connections, user-supplied VPN and proxy profiles |
| Website | [English](https://innvoices.github.io/waarp/en/) · [Русский](https://innvoices.github.io/waarp/) |
| Source and files | [INNVoices/waarp](https://github.com/INNVoices/waarp) · [Preview r2 downloads and SHA-256 checksums](https://github.com/INNVoices/waarp/releases/tag/preview-2026-11-22-r2) |
| Visuals | [Square project icon](../../build/icon.png) · [Android icon](../../fastlane/metadata/android/en-US/images/icon.png) |

**English description.** Waarp lets you choose how an application or domain connects to the network. Import a VPN or proxy profile you control, assign a browser to it and leave another application on its direct connection. The Windows client includes diagnostics for checking the connection. On Android, the system asks for VPN permission. The project publishes its source, downloads and verification instructions.

**Описание по-русски.** В Waarp можно выбрать, как приложение или сайт подключается к сети. Например, один браузер использует ваш VPN или прокси, а другое приложение выходит напрямую. На Windows результат можно проверить через диагностику соединения. На Android система запросит разрешение на VPN.

**Comparison for a directory editor.** Waarp and ProxiFyre both let Windows users choose which applications use a proxy. ProxiFyre documents per-application SOCKS5 proxying. Waarp also accepts personal VPN profiles, includes domain rules and has an Android client. This comparison concerns the per-app use case. [ProxiFyre upstream](https://github.com/wiresock/proxifyre)

## What readers can try

- **Windows.** Run the portable preview, use a profile you control and compare two applications connecting to the same destination. The distributed EXE is unsigned. The [recorded Windows test](https://github.com/INNVoices/waarp/actions/runs/47519538011/job/145672548406) routed Chrome through a controlled test peer. A second program kept the response it had received before enabling the tunnel. [Step-by-step guide](../guides/first-routes.en.md)
- **Android.** For a fresh installation, choose the debug-signed APK for the device's architecture. Its certificate differs from preview r5. Anyone with r5 should keep that installation and its data and use another device to try r2. [Installation instructions](../INSTALL.md) · [License notices for the published preview](../RELEASES.md)
- **First-time feedback.** The project invites three Windows users and two Android users to try one route. The public thread asks where they found the project, the last step they reached, whether they could verify the route and where they needed help. It accepts English and Russian. [Take part](https://github.com/INNVoices/waarp/issues/66)

For the reproducible-build story, two build procedures produced the same 100,518,040-byte unsigned ARM64 APK using the project's infrastructure. The F-Droid CLI ran the source and binary scans. The [build receipt](https://github.com/INNVoices/waarp/issues/39#issuecomment-7427895045) gives the hash, artifacts and version. Official F-Droid catalogue review is a separate step.
