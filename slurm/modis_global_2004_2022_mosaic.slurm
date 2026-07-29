#!/bin/bash
#SBATCH --job-name=cont-multiyear-mosaic
#SBATCH --array=0-37%4
#SBATCH --time=12:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_mosaic_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_mosaic_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
years_per_product=19
product_index=$((SLURM_ARRAY_TASK_ID / years_per_product))
year_index=$((SLURM_ARRAY_TASK_ID % years_per_product))
product="${products[$product_index]}"
year=$((2004 + year_index))

input_root="work/modis_regrid/global_2004_2022/by_tile/${product}"
output="work/modis_regrid/global_2004_2022/mosaic/${product}_${year}_global_monthly.nc"
report="manifests/verification/global_2004_2022/mosaic/${product}_${year}_global_monthly.json"

if [[ -s "$output" && -s "$report" ]]; then
  echo "Validated global mosaic and report already exist; skipping ${product} ${year}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete global mosaic/report pair; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/mosaic_continuous_global_year.py \
  --input-root "$input_root" \
  --tiles-file manifests/production/global_2003/tiles.txt \
  --product "$product" \
  --year "$year" \
  --output "$output" \
  --report "$report"
