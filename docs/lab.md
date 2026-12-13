# Five-app lab checklist

Use an isolated disposable PVE node, private bridge and synthetic data. Restrict inbound access before installing. Use a fresh guest per attempt. Keep earlier guests and their pinned updaters unchanged. The commands in the [README](../README.md) identify the candidate. Record the ID printed at verification, PVE version, CPU architecture, template, mode, storage type and bridge type. Redact addresses, tokens, keys, passwords and personal data.

| Guest | First smoke test | After reboot |
| --- | --- | --- |
| Vaultwarden | Start with Debian 13. Check HTTPS on port 8000 and /alive. Replace the localhost certificate or use a trusted TLS proxy before credentials. Run `update` inside the guest and choose 2 to set a unique temporary admin token. Use /admin to invite a test user. Confirm unsolicited signups fail. | Check login and a dummy vault item. Check admin access again. Repeat independently on Alpine 3.24 before approving it. |
| Nginx Proxy Manager | Use Debian 13. Claim the first account on port 81 from the isolated network immediately. Check `systemctl is-active npm openresty` and `ss -lnt`. Port 3000 should listen only on 127.0.0.1. Forward a lab hostname to a local HTTP fixture. | Check proxy, persisted host and login. Exercise certificate issuance only with authorized test infrastructure. Keep port 81 private. |
| AdGuard Home | Finish setup on port 3000. Resolve a test name and check a local block rule. | Confirm rule and DNS survive. |
| Docker VM | Check `docker version` and `docker compose version`. Check console and SSH policy before allowing traffic. | Confirm service startup and an approved local test workload. |
| HAOS VM | Complete onboarding on port 8123 with optional analytics off. | Confirm login and saved settings. |

For each proposed production variant, exercise default and advanced settings, storage and networking, cancellation, invalid selection, missing tools, blocked downloads, cleanup, retry and package maintenance. Snapshot before changes. Restore and verify previous data and guest state. Compare outbound DNS and connections against [expected dependencies](pilot.md#remaining-trust-and-traffic) during setup, first start, idle and updates. Record any unexpected destinations and whether other guests were unaffected. Keep raw diagnostics private.

Report one line per test with candidate ID, environment, app and OS, mode, pass or fail, reboot and maintenance result, unexpected traffic and redacted failure stage. Prior three-app successes are historical evidence only. Mark skipped cases pending. See [release gates](roadmap.md) before proposing a supported subset. Any changed payload needs new evidence.
