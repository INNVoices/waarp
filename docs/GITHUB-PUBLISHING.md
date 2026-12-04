# GitHub repository presentation

The repository's Markdown presentation, SVG cover, screenshots, release template and prerelease workflow live in Git. The **About panel, topics, social preview, Discussions, visibility and branch rules are repository settings**, not Markdown files. These settings require an authenticated administrator in the GitHub UI or a repository-administration API capability.

## Proposed About metadata (copy exactly)

**Description**

> Open-source VPN and proxy routing client for Windows and Android. Per-app and domain rules with your own profiles. Public preview builds.

**Website:** [Waarp on GitHub Pages](https://innvoices.github.io/waarp/). The site is deployed from the root of the `gh-pages` branch.

**Topics:** `vpn`, `proxy`, `split-tunneling`, `per-app-routing`, `windows`, `android`, `electron`, `kotlin`, `open-source`

**Social preview:** the ready-to-upload [1280×640 PNG](brand/social-preview.png) is a reviewed export of [the branded SVG](brand/waarp-cover.svg), with opaque padding for GitHub's social card. Upload it in repository settings; committing the image does not install it as the repository's social preview.

**Public check on 5 December 2026 (Moscow time).** The repository, issues, releases and Pages site are public. GitHub returned an empty description, homepage and topics list. The values above are ready for the repository owner to apply in **About → Edit repository details**. The public site already serves its social card. The repository social preview setting was not verified.

## Repository surface checklist

- [x] Branded English/Russian README
- [x] Reviewed 1280×640 social preview PNG
- [x] Desktop captures with the originating preview identified
- [x] License, security policy, contribution guide and support entrypoint
- [x] Documentation index and version-specific download matrix
- [x] GitHub auto-generated release-note category configuration
- [x] RC release notes, release intent manifest and reproducible preview workflow
- [x] Published Windows EXE and three installable Android debug APKs, with SHA-256 manifests
- [x] Native Android emulator captures with their source and preview identified
- [ ] About description/topics and social preview set in repository settings
- [ ] Production-signed Android APK and stable acceptance
- [x] Public repository and anonymously accessible release downloads

## Release workflow behavior

Updating [the release intent](../release/preview-2026-11-18.json) on main starts a native routing preflight on Windows. If it passes, the workflow prepares a draft and runs both platform builds. The final asset gate publishes the draft as a prerelease only after both platform jobs succeed. See [RELEASES.md](RELEASES.md) for exact validation and limitations.

For future preview candidates, update the workflow's pinned version checks and release intent deliberately. Do not reuse an old tag for new bytes.
