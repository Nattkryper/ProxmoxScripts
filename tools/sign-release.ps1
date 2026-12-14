# Run interactively on the owner's PC. No network or Git operations.
[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root "release\v0.5.0"
$file = Join-Path $dir "manifest.json"
$expected = "9bce1a981ad80884d8a506961f2e30610f0aacc9ce8ba5142134bb9f11a23ee9"
function Assert-ReleaseDigest([string]$Path, [string]$Hash) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Hash) {
        throw "Wrong SHA-256 for $Path"
    }
}
Assert-ReleaseDigest $file $expected
$meta = Get-Content -Raw -LiteralPath $file | ConvertFrom-Json
foreach ($item in $meta.sha256.PSObject.Properties) {
    Assert-ReleaseDigest (Join-Path $root $item.Name) $item.Value
}
$bundle = Join-Path $dir "bundle.tar"
Assert-ReleaseDigest $bundle $meta.bundle_sha256
$ssh = Join-Path $env:WINDIR "System32\OpenSSH\ssh-keygen.exe"
$keyDir = Join-Path $HOME ".ssh"
$key = Join-Path $keyDir "proxmoxscripts-release-sk"
$signers = Join-Path $dir "allowed_signers"
$sig = "$file.sig"
Write-Host "Manifest SHA-256 $expected"
Write-Host "Bundle SHA-256 $($meta.bundle_sha256)"
Write-Host "Verified all local pins."
Assert-ReleaseDigest $signers "8bee95897506aac28de59776ec93573853232b51c97f46c20d06d4867492d0cb"
if (!(Test-Path -LiteralPath $key)) { throw "Original YubiKey handle missing. Do not enroll a replacement." }
$pub = (Get-Content -LiteralPath "$key.pub" -Raw).Trim()
if ((Get-Content -LiteralPath $signers -Raw).Trim() -cne "Nattkryper/ProxmoxScripts $pub") {
    throw "Wrong release signing key"
}
$catalog = Join-Path $PSScriptRoot "sign-catalog.ps1"
& $catalog -CheckOnly
if ($CheckOnly) { return }
Get-Content -LiteralPath $file
if ((Read-Host "Type v0.5.0 to approve this exact release scope and test evidence and sign with your YubiKey") -cne 'v0.5.0') {
    throw "Cancelled"
}
& $ssh -lf "$key.pub"
if ($LASTEXITCODE -ne 0) { throw "Cannot read public fingerprint" }
Assert-ReleaseDigest $file $expected
if (!(Test-Path -LiteralPath $sig)) {
    & $ssh -Y sign -f $key -n proxmoxscripts-release $file
    if ($LASTEXITCODE -ne 0) { throw "Signature failed" }
}
Assert-ReleaseDigest $file $expected
$verifyArgs = "-Y verify -f ""$signers"" -I Nattkryper/ProxmoxScripts -n proxmoxscripts-release -s ""$sig"""
$process = Start-Process -FilePath $ssh -ArgumentList $verifyArgs -RedirectStandardInput $file -WindowStyle Hidden -Wait -PassThru
if ($process.ExitCode -ne 0) { throw "Signature verification failed" }
Write-Host "Release signature verified. Next, approve the separate update catalog."
& $catalog
Write-Host "Signed and verified both v0.5.0 files locally. No files have been published."
