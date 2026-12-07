# Developing ProxmoxScripts

The catalogue's 11 entries run as independent Bash files. Do not introduce project-side runtime dependencies between scripts. Keep installation, dry-run previews and confirmation in the selected file. The separate read-only LXC update planner is optional; no installer calls it.

Use Bash, ShellCheck, Python 3, jq and util-linux on the development computer. Run:

```bash
bash tests/run.sh
```

The runner checks Bash syntax and ShellCheck, then runs the installer and maintenance suites with simulated host and guest commands. The catalogue has a separate browser test (`python3 tests/test_catalogue.py` with Playwright and Chromium). See the [live-test checklist](live-tests.html) before testing on a disposable Proxmox VE 9 node.

The optional `proxmoxscripts.sh` launcher runs tools from a checkout when invoked with `--local`. By default it retrieves a single selected script from the release tag and verifies it against its embedded SHA-256 digest. When a runtime script changes, update the matching digest for the next release. The launcher tests check the entire list against the checkout and exercise each tool's help from a simulated remote download.
