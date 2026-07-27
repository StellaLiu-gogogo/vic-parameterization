#!/bin/bash
#SBATCH --job-name=cont-multiyear-inv
#SBATCH --array=0-37%4
#SBATCH --time=02:00:00
#SBATCH --mem=4G
#SBATCH --cpus-per-task=3
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_inventory_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_inventory_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
years_per_product=19
product_index=$((SLURM_ARRAY_TASK_ID / years_per_product))
year_index=$((SLURM_ARRAY_TASK_ID % years_per_product))
product="${products[$product_index]}"
year=$((2004 + year_index))
plan="manifests/production/${product}_2003_2022_tile_month_plan.json"
output="manifests/production/global_2004_2022/by_year/${product}_${year}_288tiles_inventory.json"
report="manifests/verification/global_2004_2022/inventory/${product}_${year}_288tiles_inventory.json"

if [[ -s "$output" && -s "$report" ]]; then
  echo "Validated inventory and report already exist; skipping ${product} ${year}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete inventory/report pair for ${product} ${year}; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/build_global_continuous_inventory.py \
  --product "$product" \
  --year "$year" \
  --plan "$plan" \
  --output "$output" \
  --report "$report" \
  --workers 3
