#!/bin/bash
#SBATCH --job-name=albedo-hdf-audit
#SBATCH --array=0-287%12
#SBATCH --time=12:00:00
#SBATCH --mem=3G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_raw_hdf_audit_%A_%a.out
#SBATCH --error=logs/albedo_raw_hdf_audit_%A_%a.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
mapfile -t tiles < manifests/production/global_2003/tiles.txt
tile="${tiles[$SLURM_ARRAY_TASK_ID]}"
inventory="manifests/production/global_albedo_2003_2022/by_tile/MCD43A3/MCD43A3_${ALBEDO_YEAR}_${tile}_inventory.json"
output="manifests/verification/global_albedo_2003_2022/raw_hdf_audit/MCD43A3_${ALBEDO_YEAR}_${tile}_raw_hdf_readability_sha256.json"
if [[ -s "$output" ]]; then
  /home/WUR/liu297/miniconda3/envs/vic_global/bin/python - "$output" <<'PY'
import json, sys
if json.load(open(sys.argv[1])).get("complete") is not True:
    raise SystemExit("Existing audit report is incomplete; refusing to overwrite")
PY
  echo "Complete raw HDF audit exists; skipping ${ALBEDO_YEAR} ${tile}"
  exit 0
fi
[[ ! -e "$output" ]] || { echo "Incomplete audit output exists; refusing overwrite" >&2; exit 1; }
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/audit_albedo_raw_hdf_tile.py \
  --inventory "$inventory" --raw-root cache/global_albedo_2003_2022 --output "$output"
