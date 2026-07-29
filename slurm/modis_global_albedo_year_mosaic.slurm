#!/bin/bash
#SBATCH --job-name=albedo-year-mosaic
#SBATCH --time=12:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_mosaic_%j.out
#SBATCH --error=logs/albedo_year_mosaic_%j.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"

input_root="work/modis_regrid/global_albedo_2003_2022/by_tile/MCD43A3"
output="work/modis_regrid/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_monthly.nc"
report="manifests/verification/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_monthly.json"

if [[ -s "$output" && -s "$report" ]]; then
  echo "Global mosaic exists; skipping MCD43A3 ${ALBEDO_YEAR}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete mosaic pair; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/mosaic_continuous_global_year.py \
  --input-root "$input_root" \
  --tiles-file manifests/production/global_2003/tiles.txt \
  --product MCD43A3 \
  --year "$ALBEDO_YEAR" \
  --output "$output" \
  --report "$report"
