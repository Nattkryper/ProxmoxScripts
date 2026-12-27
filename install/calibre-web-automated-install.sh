#!/usr/bin/env bash

# Copyright (c) 2021-2026 community-scripts ORG and ProxmoxScripts contributors
# License: MIT. Downstream integration using the shared LXC engine.
# Application: https://github.com/crocodilestick/Calibre-Web-Automated

source "${PXS_ROOT:?}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func lxc/install.func
_cs_source_func lib/forge.func
color
verb_ip6
catch_errors
setting_up_container
network_check
update_os
umask 022

msg_info "Installing Debian Docker packages"
$STD apt-get install -y docker.io docker-cli
systemctl enable -q --now docker
docker info >/dev/null || exit 115
msg_ok "Installed Docker"

msg_info "Installing Calibre-Web-Automated"
pxs_selection || exit 115
digest=$PXS_PIN
if [[ $PXS_VERSION == 4.0.8 ]]; then
  digest=$(pxs_digest "https://registry-1.docker.io/v2/crocodilestick/calibre-web-automated/manifests/v4.0.8") || exit 115
  [[ $digest == "$PXS_PIN" ]] || exit 115
fi
[[ $digest =~ ^[0-9a-f]{64}$ ]] || exit 115
image="docker.io/crocodilestick/calibre-web-automated@sha256:$digest"
docker pull "$image" || exit 115
mkdir /srv/cwa || exit 115
printf '%s %s\n' "$PXS_VERSION" "$digest" >/srv/cwa/.pxs-release || exit 115
printf '%s\n' "$digest" >/srv/cwa/.pxs-history || exit 115
install -d -m 750 -o 1000 -g 1000 /srv/cwa/{config,ingest,library}
docker run -d --name calibre-web-automated --restart unless-stopped --pull=never \
  -e PUID=1000 -e PGID=1000 -e TZ=Etc/UTC \
  -v /srv/cwa/config:/config -v /srv/cwa/ingest:/cwa-book-ingest \
  -v /srv/cwa/library:/calibre-library -p 8083:8083 "$image" || exit 115
curl -qfsS --retry 40 --retry-delay 3 --retry-all-errors --max-time 5 http://127.0.0.1:8083/ >/dev/null || exit 115
msg_ok "Installed Calibre-Web-Automated"

motd_ssh
customize
cleanup_lxc
