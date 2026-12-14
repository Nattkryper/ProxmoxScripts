# ProxmoxScripts experimental pilot

Based on Community Scripts by tteck and the Community Scripts contributors. This is an independent downstream build. The included [application license](LICENSE) and [engine license](vendor/core/LICENSE) retain the upstream MIT notices. Original source credits remain in the files.

The imported revisions and original blob IDs are in [the manifest](upstream/manifest.json), [original inventory](upstream/files.json) and [expansion inventory](upstream/expansion.json). Downstream changes restrict the pilot to local helpers, remove external reporting, lock application and VM downloads, stage the guest update files and use Docker's signed APT repository. See the [additional inventory](upstream/four-lxcs.json) for MQTT, Zigbee2MQTT and Jellyfin. Calibre-Web-Automated uses a downstream integration. No guest software, third-party disk image or Docker signing key is bundled.

This archive is experimental and unsigned. It has no production approval.

IP-Tag is adapted from community-scripts/ProxmoxVE tools/pve/add-iptag.sh by MickLesk (Canbiz) and Desert_Gamer. Copyright (c) 2021-2026 community-scripts ORG. MIT, see LICENSE and upstream/manifest.json.
