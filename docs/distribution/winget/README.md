# Windows preview package managers

The WinGet candidate uses the identifier `INNVoices.Waarp.Preview`. The Scoop candidate is [waarp-preview.json](../waarp-preview.json). Both point to the published, unsigned Windows x64 portable executable. The package version is `1.0.0`; its release channel is [public preview](https://github.com/INNVoices/waarp/releases/tag/preview-2026-11-22-r2). These are project-hosted candidates. A community feed listing requires its own submission and review.

[Microsoft documents portable installers](https://learn.microsoft.com/windows/package-manager/package/manifest). WinGet manages a per-user copy of the executable and gives it the command alias `waarp-preview`. Scoop manages a per-user application directory and Start menu shortcut. Running the VPN tunnel still requires administrator permission.

## Install the project-hosted Scoop preview

With Scoop installed, run the first command in PowerShell. The second command checks the same project URL for a newer package version. Close Waarp before upgrading or removing it.

```powershell
scoop install https://raw.githubusercontent.com/INNVoices/waarp/main/docs/distribution/waarp-preview.json
scoop update waarp-preview
scoop uninstall waarp-preview
```

## Windows acceptance

[Windows distribution acceptance](../../../.github/workflows/windows-distribution.yml) runs Scoop and WinGet separately on fresh GitHub-hosted Windows Server 2025 runners. It installs [the published 0.4.1-rc.5 preview](https://github.com/INNVoices/waarp/releases/tag/preview-2026-11-18-r6), launches the installed program, imports one synthetic loopback profile and exits. Each manager replaces the old program with the published 1.0.0 preview. The next launch must recover the original profile and settings from the encrypted default store with the VPN off. Uninstall must remove the managed executable and shortcut or alias, and preserve the byte-identical user store. The artifact records the installed SHA-256 digests, Authenticode status and completed stages.

The Scoop test uses the [historical project manifest](../scoop/history/0.4.1-rc.5/waarp-preview.json) and current manifest as successive revisions of a private test bucket. Separately, the test removes the private bucket, installs the current release from the public project URL, verifies the stored update origin, asks Scoop to check the current version, and uninstalls it. The public URL currently serves a single version. WinGet registers a local portable under its local-manifest source. The test validates both manifests, uses `winget install --manifest` for each version, checks that the same per-user registration now points to version 1.0.0, then uses `winget uninstall --product-code` for that registration. A catalog upgrade by package ID requires a catalog listing. Its historical manifest is assembled from the published 0.4.1-rc.5 metadata for this test. The current three-file manifest can also be checked from the repository root:

```powershell
winget validate --manifest docs/distribution/winget/INNVoices.Waarp.Preview/1.0.0
```

The [Scoop manifest reference](https://github.com/ScoopInstaller/Scoop/wiki/App-Manifests) and [WinGet contribution guide](https://github.com/microsoft/winget-pkgs/blob/master/CONTRIBUTING.md) describe the respective distribution formats and review processes.
