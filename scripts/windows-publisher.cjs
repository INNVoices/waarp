// Explicit opt-in for a retained certificate in the Windows certificate store.
// electron-builder passes the public thumbprint to SignTool; the private key stays with its provider.
const { build } = require('../package.json')
const thumbprint = process.env.WAARP_WINDOWS_PUBLISHER_THUMBPRINT

if (!/^[0-9a-f]{40}$/i.test(thumbprint || '')) {
  throw new Error('Set WAARP_WINDOWS_PUBLISHER_THUMBPRINT to the approved Windows code-signing certificate thumbprint.')
}

module.exports = {
  ...build,
  forceCodeSigning: true,
  win: {
    ...build.win,
    // The signature on a PE changes its bytes. Keep the upstream engine pins intact.
    signExts: ['!sing-box.exe', '!libcronet.dll'],
    signtoolOptions: { certificateSha1: thumbprint, signingHashAlgorithms: ['sha256'] }
  }
}
