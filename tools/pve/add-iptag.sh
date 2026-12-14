#!/bin/bash -p

# Copyright (c) 2021-2026 community-scripts ORG
# Author: MickLesk (Canbiz) && Desert_Gamer
# License: MIT

function header_info {
  clear
  cat <<"EOF"
 ___ ____     _____
|_ _|  _ \ _ |_   _|_ _  __ _
 | || |_) (_)  | |/ _` |/ _` |
 | ||  __/ _   | | (_| | (_| |
|___|_|   (_)  |_|\__,_|\__, |
                        |___/
EOF
}

# Downstream host tool. Only the authenticated local helper may run.
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $PXS_MODE == add-iptag ]] || exit 115
source "${PXS_ROOT:?}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
helper=$(_pxs_file tools/pve/add-iptag.py) || exit 115
if [[ ${1:-} == --check ]]; then
  header_info
  exec /usr/bin/python3 -I "$helper" --check
fi
exec /usr/bin/python3 -I "$helper" --menu
