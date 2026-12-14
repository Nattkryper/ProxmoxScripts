# Signing the v0.7.0 release

The owner signs the exact manifest on a trusted PC. A valid signature authenticates the file hashes, release scope and limitations. It cannot establish that an installation is safe or that every combination has been tested.

## Windows with a FIDO2 YubiKey

Use [Yubico's FIDO2 instructions](https://developers.yubico.com/SSH/Securing_SSH_with_FIDO2.html) and [OpenSSH signing documentation](https://man.openbsd.org/ssh-keygen). For this procedure use a key supporting Ed25519 security-key credentials. Keep any other security keys unplugged during enrollment.

1. Rebuild with `python tools/bundle.py` if needed. Inspect [the manifest](../release/v0.7.0/manifest.json) and compare the approved hash independently. From the project folder run `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\sign-release.ps1 -CheckOnly`.
2. Run the same command without `-CheckOnly`. Review the evidence. Type the exact version to approve the stated scope. This version requires the existing security-key handle and public signer. It cannot enroll a replacement.
3. Choose the physical security key. Respond to PIN and touch prompts locally. A file passphrase is separate from the security-key PIN. Save the encrypted handle and public key from `~/.ssh/proxmoxscripts-release-sk` and its `.pub` companion in a secure backup. This setup needs the handle and the physical device. Do not reset the YubiKey if enrollment fails.
4. The script writes the detached signature beside the manifest. It verifies locally. Compare the fingerprint printed by `ssh-keygen -lf "$HOME\.ssh\proxmoxscripts-release-sk.pub"` to the public release fingerprint via an independent channel. Never commit the handle, PIN or passphrase.
5. Review the empty catalog in `release/v0.7.0/updates.json`. The release script starts the catalog signer automatically. Type `v0.7.0` again and touch the key when prompted. Its separate SSH namespace authorizes only the listed migrations. Every future release needs a signed catalog, even when empty.
6. Confirm the pre-staged deterministic archive at `release/v0.7.0/bundle.tar`, then run `python tests/release.py` before publishing. Distribute only an immutable version. Signing alone does not push files.

## Trust and withdrawal

Review the owner's current release status over a trusted channel before each deployment. A pinned offline verifier cannot learn about subsequent withdrawals. Stop on a withdrawn digest, an unrecognized fingerprint or a missing signature. Keep earlier immutable copies. For planned rotation sign a transition naming the new fingerprint with the old key and independently confirm the replacement. For loss or compromise, withdraw affected versions, publish the incident and confirm a replacement out of band. Never replace existing signed files. After a node has verified v0.2.0 it refuses v0.1.0. Use tested guest backups for recovery.


## Publishing for the permanent launcher

The installed [pxs1](../pxs1) checks GitHub's public latest-release metadata on demand. Use a new increasing stable tag like `v0.8.0` and publish it as the latest full release after owner review and signing. Keep drafts, previews and unsigned builds out of Latest. The launcher accepts the single advertised release or stops. It never searches older releases for a working copy.

For each version update the version-specific manifest generation, signing pins and test fixtures. Place `manifest.json`, `manifest.json.sig` and `bundle.tar` under `release/<tag>/` in the tagged commit. Preserve the exact signed project, namespace, install-tested channel, authorization field, app registry, inventory format and verifier contract. Include the unchanged `tools/verify_release.py` and bind its hash in the signed manifest. Test with `python tests/launcher.py` and exercise the upgrade on a disposable node. Each run keeps the same verified files even if Latest changes during an install.

The pinned launcher authenticates the manifest with its own public signer, checks the signed verifier digest against its own pin, verifies the bundle and runs the inventory checks before recording a version. Preserve the root-owned state directory across reinstalls. A compromised discovery service could withhold a release or replay an already trusted version. To recover from a defective build issue a corrected higher signed version. Changes to the trust key, verifier, channel, archive format or discovery interface require an independently verified launcher replacement. The launcher never updates its own trust anchor.

Keep the hash of updates/guest.py in the signed manifest and verify it against both the tagged file and the bundled copy. Preserve the guest launcher's main() interface and the PXS_RELEASE catalog binding. Verify promotion from the preceding release, the HAOS host command and both Docker provisioning paths. Keep the updater self-contained. A guest fetches just this authenticated Python file and a separately signed catalog when required.
