#!/usr/bin/env bash
# Exercise functions and simulated PVE commands. Never launch a guest or install.
set +o posix
set -e -o pipefail
export PATH=/usr/bin:$PATH
if command -v pveversion >/dev/null || command -v qm >/dev/null || command -v pct >/dev/null; then
  echo 'Run mocks away from real PVE tools' >&2
  exit 77
fi
[[ $# == 2 && -f $1/.mock-fixture && -f $1/SHA256SUMS && ! -e $1/.git ]] || exit 64
cd "$1"
PXS_ROOT=$PWD
PXS_ID=$2
export PXS_ROOT PXS_ID
# Minimal Git for Windows lacks these coreutils. Use real SHA and file lengths.
if ! command -v sha256sum >/dev/null; then
  PYSUM=$(command -v python)
  sha256sum() {
    "$PYSUM" -c 'import hashlib, pathlib, sys
def digest(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
if sys.argv[1] == "-c":
    for row in pathlib.Path(sys.argv[2]).read_text().splitlines():
        h,p = row.split("  ",1)
        if h != digest(p): sys.exit(1)
else: print(digest(sys.argv[1]), sys.argv[1])' "$@"
  }
fi
if ! command -v stat >/dev/null; then
  stat() { wc -c <"$2"; }
fi
fail() { echo "FAIL $*" >&2; exit 1; }
reject() { if "$@"; then fail "accepted $*"; fi; }
# Fail any attempted external request. Record it even across subshells.
unexpected() { printf '%s\n' "$*" >>"$PXS_ROOT/unexpected"; return 97; }
curl() { unexpected curl "$@"; }
wget() { unexpected wget "$@"; }
git() { unexpected git "$@"; }
export DIAGNOSTICS=yes TELEMETRY_URL=https://invalid.example
export COMMUNITY_SCRIPTS_CORE_URL=https://invalid.example
verify_only() (source ./pilot.sh "$1" verify)
verify_only "$PXS_ID"
reject verify_only "$(printf '%064d' 0)"
source lib/local.func
[[ $COMMUNITY_SCRIPTS_CORE_DIR == "$PWD/vendor/core" ]] || fail roots
reject _pxs_file ../pilot.sh
reject _pxs_file install/unlisted.sh
reject pxs_digest 'https://invalid.example'
[[ $(pxs_digest https://github.com/home-assistant/operating-system/releases/download/18.4/haos_ova-18.4.qcow2.xz) == 756ec485* ]] || fail lock
(
  _cs_source_func core/build.func
  trap - EXIT ERR INT TERM HUP
  for fn in start advanced_settings build_container _pve_fetch_install_script run_os_setup explain_exit_code; do
    declare -F "$fn" >/dev/null || fail "$fn"
  done
  export PXS_MODE=adguard NSAPP=adguard var_install=adguard-install
  runtime_script_status_guard install
  reject runtime_script_status_guard update
  _pve_fetch_install_script
  _cs_source_func host/preflight.func
  declare -F run_preflight_full >/dev/null || fail preflight
  wanted=$(printf '%0128d' 1)
  printf 'Location: system/other.tar\nsha512sum: bad\n\nSHA512Sum: %s\nLocation: system/test.tar\n' "$wanted" >catalog
  [[ $(_pxs_template_sum test.tar catalog) == "$wanted" ]] || fail template-digest
  [[ -z $(_pxs_template_sum missing.tar catalog) ]] || fail template-missing
  filtered=$(printf '%s\n' 'example token=demo_value 10.2.3.4' | _tm_clean_log)
  [[ $filtered == *example* && $filtered != *demo_value* && $filtered != *10.2.3.4* ]] || fail log-filter
  if ! command -v chmod >/dev/null; then
    # The bundled Windows shell lacks chmod. Check the request only.
    chmod() { [[ $1 == 600 && $2 == errinfo.tmp ]]; }
  fi
  _eh_write_errinfo errinfo 22 'password=private_value' 17
  grep -qx 'EXIT_CODE=22' errinfo || fail local-log
  if grep -q private_value errinfo; then fail log-secret; fi
  validate_hostname lab-guest
  reject validate_hostname bad_hostname
  validate_ip_address 10.1.2.3/24
  reject validate_ip_address 10.1.2.300/24
  validate_vlan_tag 4094
  reject validate_vlan_tag 4095
  pvesh() { if [[ $2 == /cluster/nextid ]]; then echo 120; else echo '[{"vmid":120}]'; fi; }
  lvs() { echo vm-121-disk-0; }
  [[ $(get_valid_container_id) == 122 ]] || fail ct-id
  var_install=missing
  reject _pve_fetch_install_script
  export CTID=123 TEMP_DIR="$PWD"
  tar() { printf '%s\n' "$@" >tar-args; }
  pct() { printf '%s\n' "$*" >>guest-ops; }
  _pxs_stage_guest
  grep -qx 'install/adguard-install.sh' tar-args || fail guest-files
  grep -q "push 123 .* /opt/proxmoxscripts/$PXS_ID/pilot.tar" guest-ops || fail guest-push
  grep -q 'sha256sum -c SHA256SUMS' guest-ops || fail guest-check
  pct() { return 1; }
  reject _pxs_stage_guest
  reject _pxs_verify_guest
  echo 'PASS CT loader, validation, ID collisions, catalog, local logs and guest staging mocks'
)
(
  _cs_source_func pve/vm-core.func
  trap - EXIT ERR INT TERM HUP
  load_api_functions
  [[ -n $(get_header "Home Assistant OS") && -n $(get_header Docker) ]] || fail headers
  load_cloud_init_functions
  declare -F setup_cloud_init >/dev/null || fail cloud-init
  msg_ok() { :; }
  msg_error() { :; }
  msg_warn() { :; }
  pvesh() { echo 135; }
  lvs() { echo vm-135-disk-0; }
  [[ $(get_valid_nextid) == 136 ]] || fail vm-id
  export VMID=136 STORAGE=pool
  pvesm() { [[ $3 == pool ]] || return 1; printf 'Name Type\npool dir\n'; }
  vm_select_storage
  [[ $DISK_IMPORT_FORMAT == qcow2 && $DISK_REF == 136/ ]] || fail storage
  rc=0
  (export STORAGE=missing; vm_select_storage) || rc=$?
  [[ $rc == 119 ]] || fail missing-storage
  vm_dialog() { return 1; }
  (vm_prompt_vmid 136; fail 'cancel continued')
  reject vm_choose_settings_mode
  [[ $VM_SETTINGS_MODE == advanced ]] || fail advanced
  vm_dialog() { return 0; }
  vm_choose_settings_mode
  [[ $VM_SETTINGS_MODE == default ]] || fail default
  qm() { echo "$*" >>qm-calls; }
  _VM_CREATED_ID=134
  cleanup_vmid
  [[ ! -e qm-calls ]] || fail unrelated-guest
  _VM_CREATED_ID=136
  cleanup_vmid
  grep -qx 'destroy 136' qm-calls || fail cleanup
  (vm_mark_created; [[ $(trap -p ERR) == *vm_post_create_error* ]]) || fail post-create
  echo 'PASS VM loader, local cloud-init, settings, storage and scoped cleanup'

  printf 'verified' >fixture
  sum=$(sha256sum fixture | cut -d' ' -f1)
  pxs_digest() { echo "$sum"; }
  _vm_download() { cp fixture "$2"; }
  vm_fetch_image fixture "$PWD/disk" --cache --min-bytes 4
  vm_fetch_image fixture "$PWD/disk" --cache
  printf 'corrupt' >disk
  printf 'sha256sum:%s' "$sum" >disk.keep
  reject vm_fetch_image fixture "$PWD/disk" --cache
  _vm_download() { return 7; }
  reject vm_fetch_image fixture "$PWD/failed"
  [[ ! -e failed ]] && ! compgen -G 'failed.*' >/dev/null || fail network-cleanup
  sha256sum() { return 127; }
  reject pxs_verify fixture "$sum"
  echo 'PASS download, cache reuse, tampering, unavailable network and missing verifier'
)
[[ ! -e unexpected ]] || fail 'external request'
# The runner creates a private disposable copy for this destructive fixture.
echo tampered >>vendor/core/host/validate.func
reject _pxs_file vendor/core/host/validate.func
reject verify_only "$PXS_ID"
rm vendor/core/host/validate.func
reject verify_only "$PXS_ID"
echo 'PASS modified component rejection and no unexpected curl/wget/git calls'
