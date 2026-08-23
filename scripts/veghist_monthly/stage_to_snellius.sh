#!/bin/bash
# Stage the monthly veg-history forcing to Snellius, per
# vic_infra/docs/runbooks/stage-data-to-snellius.md §7.
#   - per-file md5 manifest on Anunna
#   - rsync -a --partial over SSH (run from the `staging` partition, not a login node)
#   - verify the manifest on Snellius; do NOT delete the Anunna source
#
# Usage:
#   ./stage_to_snellius.sh manifest          # step 1: write md5 manifest locally
#   ./stage_to_snellius.sh push  <ssh_host>  # step 2: rsync to Snellius
#   ./stage_to_snellius.sh verify <ssh_host> # step 3: md5 -c on Snellius, compare
set -euo pipefail

SRC=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1
DST=/projects/0/prjs2087/vic/data/forcing/veghist_monthly
MANIFEST=$SRC/md5sums.txt

cmd=${1:-}
case "$cmd" in
  manifest)
    cd "$SRC"
    # per-file md5 of the yearly files + the climatology; basenames only.
    md5sum natural_veghist_monthly_barren_fallback_v1_*.nc \
           climatology_2003_2022_barren_fallback_v1.nc > "$MANIFEST"
    echo "wrote $MANIFEST ($(wc -l < "$MANIFEST") files)"
    ;;
  push)
    host=${2:?need ssh host, e.g. snellius}
    ssh "$host" "mkdir -p $DST"
    rsync -a --partial --info=progress2 \
      "$SRC"/natural_veghist_monthly_barren_fallback_v1_*.nc \
      "$SRC"/climatology_2003_2022_barren_fallback_v1.nc \
      "$MANIFEST" \
      "$host:$DST/"
    echo "rsync complete -> $host:$DST"
    ;;
  verify)
    host=${2:?need ssh host, e.g. snellius}
    echo "verifying md5 on $host ..."
    ssh "$host" "cd $DST && md5sum -c md5sums.txt" | tee /tmp/snellius_md5_check.txt
    if grep -qvE ': OK$' /tmp/snellius_md5_check.txt; then
      echo "MISMATCH -- do not delete the Anunna source"; exit 1
    fi
    echo "all files OK on $host; Anunna source retained (runbook §7.3)"
    ;;
  *)
    echo "usage: $0 {manifest|push <host>|verify <host>}"; exit 2;;
esac
