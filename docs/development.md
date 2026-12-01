# Development principles

- Target Proxmox VE 9 initially, with Debian 12 and 13 guests.
- Native unprivileged LXC by default; no unnecessary nesting or privileges.
- Discover storage and networking rather than hardcoding personal values.
- Preview changes and obtain confirmation before modifying the host.
- Use official upstream sources, verify signatures or checksums when available, and pin versions.
- No third-party helper scripts or hidden telemetry.
- Validate Bash syntax and run ShellCheck before release; test in a disposable Proxmox environment.

Current status: read-only menu preview; no live Proxmox testing or production release.
