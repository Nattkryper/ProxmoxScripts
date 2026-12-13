# Run interactively on the owner's PC. No network or Git operations.
[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root "release\v0.1.0"
$file = Join-Path $dir "manifest.json"
$expected = "87c00d7524c6ca165f8127c10432a70cc78f0be6b4b493d32f033a5bf347cb18"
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
$bundle = Join-Path $root "dist\experimental-$($meta.candidate_id).tar"
Assert-ReleaseDigest $bundle $meta.bundle_sha256
$ssh = Join-Path $env:WINDIR "System32\OpenSSH\ssh-keygen.exe"
$keyDir = Join-Path $HOME ".ssh"
$key = Join-Path $keyDir "proxmoxscripts-release-sk"
$signers = Join-Path $dir "allowed_signers"
$sig = "$file.sig"
Write-Host "Manifest SHA-256 $expected"
Write-Host "Bundle SHA-256 $($meta.bundle_sha256)"
Write-Host "Verified all local pins."
if ($CheckOnly) { return }
Get-Content -LiteralPath $file
if ((Read-Host "Type v0.1.0 to approve this exact install-only scope and sign with your YubiKey") -cne 'v0.1.0') {
    throw "Cancelled"
}
if (!(Test-Path -LiteralPath $key)) {
    if ((Test-Path -LiteralPath "$key.pub") -or (Test-Path -LiteralPath $sig) -or (Test-Path -LiteralPath $signers)) {
        throw "Existing release key material found. Restore the original handle."
    }
    if (!(Test-Path -LiteralPath $keyDir)) { New-Item -ItemType Directory -Path $keyDir | Out-Null }
    & $ssh -t ed25519-sk -O verify-required -C ProxmoxScripts-release -f $key
    if ($LASTEXITCODE -ne 0) { throw "Security key enrollment failed" }
}
$pub = (Get-Content -LiteralPath "$key.pub" -Raw).Trim()
if ($pub -notmatch '^sk-ssh-ed25519@openssh.com [A-Za-z0-9+/=]+( [^\r\n]*)?$') { throw "Unexpected public key type" }
$line = "Nattkryper/ProxmoxScripts $pub"
if (Test-Path -LiteralPath $signers) {
    if ((Get-Content -LiteralPath $signers -Raw).Trim() -cne $line) { throw "Signer mismatch" }
} else {
    [IO.File]::WriteAllText($signers, "$line" + [char]10, [Text.Encoding]::ASCII)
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
Write-Host "Signed and verified v0.1.0 locally. No files have been published."
