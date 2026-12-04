[CmdletBinding()]
param(
    [string[]] $Path,
    [ValidatePattern('^[a-fA-F0-9]{40}$')]
    [string] $Thumbprint = $env:WAARP_WINDOWS_PUBLISHER_THUMBPRINT
)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Thumbprint)) { throw 'An approved certificate thumbprint is required.' }

if (-not $Path) {
    $root = Split-Path $PSScriptRoot -Parent
    $version = (Get-Content -LiteralPath (Join-Path $root 'package.json') -Raw | ConvertFrom-Json).version
    $Path = @(
        (Join-Path $root 'dist/win-unpacked/Waarp.exe')
        (Join-Path $root "dist/Waarp-$version-portable.exe")
    )
}

$verified = foreach ($file in $Path) {
    $item = Get-Item -LiteralPath $file
    $signature = Get-AuthenticodeSignature -LiteralPath $item.FullName
    if ($signature.Status -ne 'Valid' -or $signature.SignatureType -ne 'Authenticode') {
        throw "A valid embedded Authenticode signature is required on $($item.Name) (status $($signature.Status))."
    }
    if ($signature.SignerCertificate.Thumbprint -ne $Thumbprint) {
        throw "The signer of $($item.Name) does not match the approved publisher."
    }
    if (-not $signature.TimeStamperCertificate) { throw "Missing signing timestamp on $($item.Name)." }
    [pscustomobject]@{
        file = $item.Name
        sha256 = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        signerThumbprint = $signature.SignerCertificate.Thumbprint
        timestampSignerThumbprint = $signature.TimeStamperCertificate.Thumbprint
    }
}
ConvertTo-Json -InputObject @($verified)
