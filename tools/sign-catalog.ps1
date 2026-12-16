# Run interactively on the owner's PC. No network or Git operations.
[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root "release\v0.8.1"
$file = Join-Path $dir "updates.json"
$expected = "249f347eaa1a7bf13f91be312632b796b0ce6508427eeac2a64cda7903c5f460"
function Assert-ReleaseDigest([string]$Path, [string]$Hash) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Hash) {
        throw "Wrong SHA-256 for $Path"
    }
}
Assert-ReleaseDigest $file $expected
$ssh = Join-Path $env:WINDIR "System32\OpenSSH\ssh-keygen.exe"
$keyDir = Join-Path $HOME ".ssh"
$key = Join-Path $keyDir "proxmoxscripts-release-sk"
$signers = Join-Path $dir "allowed_signers"
$sig = "$file.sig"
Write-Host "Update catalog SHA-256 $expected"
Write-Host "Empty catalog. No catalog migrations. The release separately authorizes signed AdGuard and interactive official-source updates."
Assert-ReleaseDigest $signers "8bee95897506aac28de59776ec93573853232b51c97f46c20d06d4867492d0cb"
if (!(Test-Path -LiteralPath $key)) { throw "Original YubiKey handle missing. Do not enroll a replacement." }
$pub = (Get-Content -LiteralPath "$key.pub" -Raw).Trim()
if ((Get-Content -LiteralPath $signers -Raw).Trim() -cne "Nattkryper/ProxmoxScripts $pub") {
    throw "Wrong release signing key"
}
if ($CheckOnly) { return }
Get-Content -LiteralPath $file
if ((Read-Host "Type v0.8.1 to approve the empty update catalog only and sign with your YubiKey") -cne 'v0.8.1') {
    throw "Cancelled"
}
& $ssh -lf "$key.pub"
if ($LASTEXITCODE -ne 0) { throw "Cannot read public fingerprint" }
Assert-ReleaseDigest $file $expected
if (!(Test-Path -LiteralPath $sig)) {
    & $ssh -Y sign -f $key -n proxmoxscripts-updates-v1 $file
    if ($LASTEXITCODE -ne 0) { throw "Signature failed" }
}
Assert-ReleaseDigest $file $expected
$verifyArgs = "-Y verify -f ""$signers"" -I Nattkryper/ProxmoxScripts -n proxmoxscripts-updates-v1 -s ""$sig"""
$process = Start-Process -FilePath $ssh -ArgumentList $verifyArgs -RedirectStandardInput $file -WindowStyle Hidden -Wait -PassThru
if ($process.ExitCode -ne 0) { throw "Signature verification failed" }
Write-Host "Signed and verified v0.8.1 catalog locally. No files have been published."
