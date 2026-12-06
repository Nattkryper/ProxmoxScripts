# Developing ProxmoxScripts

The catalogue's 11 entries run as independent Bash files. Do not introduce project-side runtime dependencies between scripts. Keep installation, dry-run previews and confirmation in the selected file. The separate read-only LXC update planner is optional; no installer calls it.

Use Bash, ShellCheck, Python 3, jq and util-linux on the development computer. Run:

```bash
bash tests/run.sh
```

The runner checks Bash syntax and ShellCheck, then runs the installer and maintenance suites with simulated host and guest commands. The catalogue has a separate browser test (`python3 tests/test_catalogue.py` with Playwright and Chromium). See the [live-test checklist](live-tests.html) before testing on a disposable Proxmox VE 9 node.

The [published beta](https://github.com/Nattkryper/ProxmoxScripts/releases/tag/v0.1.0-beta.1) preserves the legacy bootstrap and framework for historical links. New user instructions should point to individual scripts in the catalogue, not those legacy launchers.
