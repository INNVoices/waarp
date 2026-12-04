[CmdletBinding()]
param([Parameter(Mandatory)][ValidateSet('Scoop', 'WinGet')] [string] $Manager)

$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Run only on a disposable GitHub-hosted Windows runner.'
}
$root = Join-Path $env:RUNNER_TEMP ("waarp-distribution-" + [guid]::NewGuid())
$out = Join-Path $PWD 'out/distribution'
New-Item -ItemType Directory -Path $root, $out -Force | Out-Null
$store = Join-Path $env:APPDATA 'Waarp/waarp.json'
if (Test-Path $store) { throw 'Refusing to touch an existing profile store.' }

$manifest = 'docs/distribution/waarp-preview.json'
$historical = 'docs/distribution/scoop/history/0.4.1-rc.5/waarp-preview.json'
$wingetId = 'INNVoices.Waarp.Preview'
$wingetDir = "docs/distribution/winget/$wingetId/1.0.0"
$old = Get-Content -Raw $historical | ConvertFrom-Json
$new = Get-Content -Raw $manifest | ConvertFrom-Json
$report = [ordered]@{ manager = $Manager; source = $env:GITHUB_SHA; runId = $env:GITHUB_RUN_ID
    attempt = $env:GITHUB_RUN_ATTEMPT; passed = $false; stages = @(); binaries = @() }

# Scoop's entry script uses exit codes. Run commands in a child process so a package
# manager's "exit" can never terminate the evidence writer.
function Invoke-Checked([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$Command $($Arguments[0]) exited $LASTEXITCODE" }
}
function Test-Binary([string]$Path, $Package) {
    $hash = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -ne $Package.architecture.'64bit'.hash) { throw 'Installed bytes differ from the published digest.' }
    $report.binaries += @{ version = $Package.version; sha256 = $hash
        bytes = (Get-Item -LiteralPath $Path).Length
        authenticode = (Get-AuthenticodeSignature -FilePath $Path).Status.ToString() }
}
function Test-Profile([string]$Phase, [string]$Exe) {
    Invoke-Checked node @('scripts/distribution/installed-profile.mjs', $Phase, $Exe, $Manager)
    $report.stages += $Phase
}
function Invoke-Scoop([string[]]$Arguments) {
    Invoke-Checked pwsh (@('-NoLogo', '-NoProfile', '-File', $script:scoopCli) + $Arguments)
}
function Get-ScoopExecutable($Package) {
    $expected = Join-Path $env:SCOOP ("apps/waarp-preview/current/" + $Package.shortcuts[0][0])
    if (!(Test-Path $script:shortcut -PathType Leaf)) { throw 'Missing Scoop Start menu shortcut.' }
    $shortcutTarget = (New-Object -ComObject WScript.Shell).CreateShortcut($script:shortcut).TargetPath
    if ([IO.Path]::GetFullPath($shortcutTarget) -ne [IO.Path]::GetFullPath($expected)) { throw 'Unexpected shortcut target.' }
    return $shortcutTarget
}
function Invoke-ScoopLifecycle {
    $env:SCOOP = Join-Path $root 'scoop'
    $env:XDG_CONFIG_HOME = Join-Path $root 'config'
    $installer = Join-Path $root 'install-scoop.ps1'
    Invoke-WebRequest 'https://raw.githubusercontent.com/ScoopInstaller/Install/e983215f03f87e63e341337fe106fb5fc9c35bd1/install.ps1' -OutFile $installer
    if ((Get-FileHash $installer).Hash -ne '4D2E09DDC6DEBA5268DC8125F5234C16327CC3F39B104172E91FE3838AC9C639') { throw 'Unexpected Scoop installer digest.' }
    Unblock-File -LiteralPath $installer
    Invoke-Checked pwsh @('-NoLogo', '-NoProfile', '-File', $installer, '-ScoopDir', $env:SCOOP, '-RunAsAdmin')
    $core = Join-Path $env:SCOOP 'apps/scoop/current'
    $revision = 'e6aa3b366bdee8ed138c1e0f7b85192ebdd35d0f'
    Invoke-Checked git @('-C', $core, 'checkout', '--detach', $revision)
    $script:scoopCli = Join-Path $core 'bin/scoop.ps1'
    $env:PATH = "$(Join-Path $env:SCOOP 'shims');$env:PATH"
    Invoke-Scoop @('config', 'last_update', (Get-Date).ToString('o'))
    $report.managerVersion = $revision

    # A private two-revision bucket exercises the real manager update. Both
    # manifests reference authentic public releases and retain their real versions.
    $source = Join-Path $root 'test-bucket'
    New-Item -Type Directory -Path "$source/bucket" -Force | Out-Null
    $bucketFile = Join-Path $source 'bucket/waarp-preview.json'
    Copy-Item $historical $bucketFile
    Invoke-Checked git @('init', '-b', 'main', $source)
    Invoke-Checked git @('-C', $source, 'add', 'bucket/waarp-preview.json')
    Invoke-Checked git @('-C', $source, '-c', 'user.name=CI', '-c', 'user.email=ci@localhost', 'commit', '-m', 'Use published r6')
    Invoke-Scoop @('bucket', 'add', 'waarp-local', ([uri]$source).AbsoluteUri)
    Invoke-Scoop @('install', 'waarp-local/waarp-preview')
    $script:shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Scoop Apps/Waarp Preview.lnk'
    $first = Get-ScoopExecutable $old
    Test-Binary $first $old
    Test-Profile seed $first

    Copy-Item $manifest $bucketFile -Force
    Invoke-Checked git @('-C', $source, 'add', 'bucket/waarp-preview.json')
    Invoke-Checked git @('-C', $source, '-c', 'user.name=CI', '-c', 'user.email=ci@localhost', 'commit', '-m', 'Use published 1.0.0')
    $bucket = Join-Path $env:SCOOP 'buckets/waarp-local'
    Invoke-Checked git @('-C', $bucket, 'pull', '--ff-only')
    Invoke-Scoop @('update', 'waarp-preview')
    $second = Get-ScoopExecutable $new
    Test-Binary $second $new
    Test-Profile restore $second
    $before = (Get-FileHash $store).Hash

    Invoke-Scoop @('uninstall', 'waarp-preview')
    if ((Test-Path $script:shortcut) -or (Test-Path "$env:SCOOP/apps/waarp-preview")) { throw 'Scoop left the app or its shortcut installed.' }
    if ((Get-FileHash $store).Hash -ne $before) { throw 'Scoop uninstall changed the profile store.' }

    # Exercise the user-facing raw manifest without the private test bucket.
    Invoke-Scoop @('bucket', 'rm', 'waarp-local')
    $publicUrl = 'https://raw.githubusercontent.com/INNVoices/waarp/main/docs/distribution/waarp-preview.json'
    $published = Invoke-RestMethod -Uri $publicUrl
    Invoke-Scoop @('install', $publicUrl)
    $installed = Get-ScoopExecutable $published
    Test-Binary $installed $published
    $origin = Get-Content -Raw (Join-Path (Split-Path $installed) 'scoop-install.json') | ConvertFrom-Json
    if ($origin.url -ne $publicUrl -or $origin.bucket) { throw 'Scoop did not retain the project manifest URL as its update source.' }
    Invoke-Scoop @('update', 'waarp-preview')
    if ((Get-FileHash (Get-ScoopExecutable $published)).Hash -ne $published.architecture.'64bit'.hash) { throw 'Unexpected current release after checking the project URL for updates.' }
    Invoke-Scoop @('uninstall', 'waarp-preview')
    if ((Test-Path $script:shortcut) -or (Test-Path "$env:SCOOP/apps/waarp-preview") -or (Get-FileHash $store).Hash -ne $before) { throw 'Scoop project URL uninstall failed its payload or profile check.' }
    $report.directUrl = @{ source = $publicUrl; version = $published.version; installed = $true; checkedCurrentVersion = $true; uninstalled = $true }
}
function Get-WinGetExecutable {
    $base = Join-Path $env:LOCALAPPDATA 'Microsoft/WinGet/Packages'
    $dirs = @(Get-ChildItem $base -Directory -Filter "${wingetId}_*")
    if ($dirs.Count -ne 1) { throw "Expected one installed portable package directory, got $($dirs.Count)." }
    $files = @(Get-ChildItem $dirs[0].FullName -Filter '*.exe' -File)
    if ($files.Count -ne 1) { throw 'Expected one managed portable executable.' }
    return $files[0].FullName
}
function Get-WinGetRegistration($Package) {
    $keys = @(Get-ItemProperty 'HKCU:/Software/Microsoft/Windows/CurrentVersion/Uninstall/*' |
        Where-Object { $_.WinGetPackageIdentifier -eq $wingetId })
    if ($keys.Count -ne 1 -or $keys[0].DisplayVersion -ne $Package.version) {
        throw "Expected one registered user-scope portable at $($Package.version)."
    }
    return $keys[0].PSChildName
}
function Invoke-WinGetLifecycle {
    # Use Microsoft's supported PowerShell bootstrap on the hosted Server 2025
    # runner. Install the manifest with the CLI itself, not a substitute copy command.
    Install-Module Microsoft.WinGet.Client -RequiredVersion 1.29.380 -Scope CurrentUser -Repository PSGallery -Force
    Import-Module Microsoft.WinGet.Client -RequiredVersion 1.29.380
    Repair-WinGetPackageManager -Version '1.29.380' -Force
    $command = Get-Command winget.exe -ErrorAction SilentlyContinue
    $script:winget = if ($command) { $command.Source } else {
        Join-Path (Get-AppxPackage Microsoft.DesktopAppInstaller).InstallLocation 'winget.exe'
    }
    $report.managerVersion = (& $script:winget --version | Out-String).Trim()
    Invoke-Checked $script:winget @('settings', '--enable', 'LocalManifestFiles')
    # Local manifests are incompatible with --source. Keep this disposable
    # machine from contacting the Microsoft Store for an unrelated catalog.
    $sources = & $script:winget source list
    if ($LASTEXITCODE -ne 0) { throw 'Cannot list WinGet sources.' }
    if (($sources -join [Environment]::NewLine) -match '(?m)^\s*msstore\s') {
        Invoke-Checked $script:winget @('source', 'remove', '--name', 'msstore')
    }
    $previous = Join-Path $root 'winget-r6'
    New-Item -Type Directory -Path $previous | Out-Null
    foreach ($f in Get-ChildItem $wingetDir -Filter '*.yaml') {
        $s = Get-Content $f.FullName -Raw
        $s = $s.Replace($new.architecture.'64bit'.url, $old.architecture.'64bit'.url).Replace($new.architecture.'64bit'.hash.ToUpperInvariant(), $old.architecture.'64bit'.hash.ToUpperInvariant())
        $s = $s.Replace('preview-2026-11-22-r2', 'preview-2026-11-18-r6').Replace("PackageVersion: $($new.version)", "PackageVersion: $($old.version)")
        Set-Content -LiteralPath (Join-Path $previous $f.Name) -Value $s -Encoding utf8
    }
    Invoke-Checked $script:winget @('validate', '--manifest', $previous)
    Invoke-Checked $script:winget @('validate', '--manifest', $wingetDir)
    $report.stages += 'validate'
    Invoke-Checked $script:winget @('install', '--manifest', $previous, '--scope', 'user', '--silent', '--disable-interactivity')
    $first = Get-WinGetExecutable
    $productCode = Get-WinGetRegistration $old
    Test-Binary $first $old
    Test-Profile seed $first
    # Local manifests have no catalog identity for 'upgrade --manifest'. WinGet
    # can replace a portable via 'install' when its ID and source still match.
    Invoke-Checked $script:winget @('install', '--manifest', $wingetDir, '--scope', 'user', '--silent', '--disable-interactivity')
    $second = Get-WinGetExecutable
    if ((Get-WinGetRegistration $new) -ne $productCode) { throw 'WinGet changed the registered portable identity.' }
    if ($first -ne $second -and (Test-Path $first)) { throw 'The previous portable remained installed.' }
    Test-Binary $second $new
    Test-Profile restore $second
    $before = (Get-FileHash $store).Hash
    $report.localManifestReplacement = @{ original = $old.version; current = $new.version; sameRegistration = $true; productCode = $productCode }
    Invoke-Checked $script:winget @('uninstall', '--product-code', $productCode, '--silent', '--disable-interactivity')
    if (Test-Path -LiteralPath "HKCU:/Software/Microsoft/Windows/CurrentVersion/Uninstall/$productCode") { throw 'WinGet left the portable registered.' }
    if ((Test-Path -LiteralPath $second) -or (Test-Path (Join-Path $env:LOCALAPPDATA 'Microsoft/WinGet/Links/waarp-preview.exe'))) { throw 'WinGet left the app or its alias installed.' }
    if ((Get-FileHash $store).Hash -ne $before) { throw 'WinGet uninstall changed the profile store.' }
}
try {
    if ($Manager -eq 'Scoop') { Invoke-ScoopLifecycle } else { Invoke-WinGetLifecycle }
    $report.stages += 'uninstall'
    $report.profileRetainedAfterUninstall = $true
    $report.passed = $true
} finally {
    $report | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $out "$Manager-result.json") -Encoding utf8
}
