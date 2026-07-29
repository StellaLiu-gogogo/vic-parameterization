#!/bin/bash
#SBATCH --job-name=albedo-year-agg
#SBATCH --array=0-287%12
#SBATCH --time=04:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_aggregate_%A_%a.out
#SBATCH --error=logs/albedo_year_aggregate_%A_%a.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
[[ "$ALBEDO_YEAR" =~ ^20(0[3-9]|1[0-9]|2[0-2])$ ]]

mapfile -t tiles < manifests/production/global_2003/tiles.txt
tile="${tiles[$SLURM_ARRAY_TASK_ID]}"
inventory="manifests/production/global_albedo_2003_2022/by_tile/MCD43A3/MCD43A3_${ALBEDO_YEAR}_${tile}_inventory.json"
download_report="manifests/verification/global_albedo_2003_2022/downloads/MCD43A3_${ALBEDO_YEAR}_${tile}.json"
output="work/modis_regrid/global_albedo_2003_2022/by_tile/MCD43A3/MCD43A3_${ALBEDO_YEAR}_${tile}_monthly.nc"
report="manifests/verification/global_albedo_2003_2022/aggregation/MCD43A3_${ALBEDO_YEAR}_${tile}.json"

test -s "$inventory"
test -s "$download_report"
if [[ -s "$output" && -s "$report" ]]; then
  echo "Aggregation output exists; skipping MCD43A3 ${ALBEDO_YEAR} ${tile}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete aggregation pair; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/aggregate_continuous_tile_year.py \
  --inventory "$inventory" \
  --raw-root cache/global_albedo_2003_2022 \
  --mcd12-root cache/raw \
  --output "$output" \
  --report "$report" \
  --oversample 20
