# Shared framework

This is an experimental PVE distribution. The registry controls lab eligibility. Production approval is separate and currently empty.

## Adding an application

1. Review a specific upstream revision and all code reachable on success, failure, retry and update. Preserve the license and per-file credits. Record new imports separately in the manifest. Keep the historical inventory of the first 31 blobs intact.
2. For a container add `ct/<slug>.sh` and `install/<slug>-install.sh`. Keep menus and OS defaults in the existing upstream flow. The CT entry holds update logic. For a VM use `vm/<slug>-vm.sh`. Only include `install/<slug>-guest.sh` when guest provisioning needs a separate script. Add the local text header under `vendor/core/headers/<kind>/<header>`.
3. Add one tab-separated row to [applications.tsv](../policy/applications.tsv). The fields are slug, kind, OS list, header name, optional VM guest helper, GitHub repository, release tag, asset pattern and executable name. Use a dash for unused fields. Slugs are lowercase alphanumeric with optional hyphens. The names list, verify and the update- prefix are reserved. The OS list is comma-separated for CTs. A VM helper uses the keyword guest.
4. Record one row per approved download in [artifacts.lock](../policy/artifacts.lock). Each row holds the slug, digest and URL. The selected app can only resolve its own exact URL and SHA-256 or SHA-512 pair. Keep supplier verification evidence for each asset. Native APT and APK policies still require separate review.
5. Compare `python3 tests/check.py --report` against [execution.tsv](../policy/execution.tsv). Review every changed operation before updating the baseline. Add app tests, run both offline suites and follow [the release gates](roadmap.md). Refresh pins for the whole candidate. Existing installations keep their original framework until an explicit migration.

## Shared execution paths

[The builder](../tools/bundle.py) validates the registry and selects the registered paths. An extra file dropped into ct, install or vm cannot auto-register itself. [The dispatcher](../pilot.sh) verifies the inventory, then [pxs_select](../lib/local.func) resolves a slug, checks the entry paths and fixes the selected properties for the process. The same slug travels across LXC installation, retry and the guest update launcher. The PVE backend checks OS and installer identity before creating the container. VM updates via the CT route are refused.

[The shared forge helper](../vendor/core/lib/forge.func) retains [the upstream GitHub wrapper](https://github.com/community-scripts/core/blob/12d3081e45f10ab2cf0d257d16c3e1c6ec0d3854/lib/forge.func#L2690-L2692). It supports the prebuild argument form for a pinned tar.gz with one top-level directory containing an executable of the same name. The latest argument resolves to the registered tag locally. Use `pxs_install_prebuild /opt/AdGuardHome` for the registry-driven form. The helper checks the digest before extraction, stages under the destination parent and refuses an existing target. Alpine upgrades stage separately and replace the executable after the version check. Debian keeps the native UI update flow.

The active applications do not require the upstream general database, runtime, driver or other provider installers. Those modules are outside the reviewed bundle. Add support for new asset layouts or providers in shared code only after dependency review. Unsupported requests must fail without a remote fallback.

## Evidence

The tests use a synthetic second CT, mock PVE commands, a temporary executable-shaped file that is never run, and negative tests for unregistered names, incorrect OS choices, wrong supplier, wrong version, tampered archives and cross-app locks. The [pilot report](pilot.md) separates these results from real PVE testing.
