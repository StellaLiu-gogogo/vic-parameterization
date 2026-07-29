#!/bin/bash
#SBATCH --job-name=albedo-global-inv
#SBATCH --array=0-19%4
#SBATCH --time=03:00:00
#SBATCH --mem=4G
#SBATCH --cpus-per-task=3
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_global_inventory_%A_%a.out
#SBATCH --error=logs/albedo_global_inventory_%A_%a.err

set -euo pipefail

year=$((2003 + SLURM_ARRAY_TASK_ID))
plan="manifests/production/MCD43A3_2003_2022_tile_month_plan.json"
output="manifests/production/global_albedo_2003_2022/by_year/MCD43A3_${year}_288tiles_inventory.json"
report="manifests/verification/global_albedo_2003_2022/inventory/MCD43A3_${year}_288tiles_inventory.json"

if [[ -s "$output" && -s "$report" ]]; then
  echo "Validated inventory and report already exist; skipping MCD43A3 ${year}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete inventory/report pair for MCD43A3 ${year}; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/build_global_continuous_inventory.py \
  --product MCD43A3 \
  --year "$year" \
  --plan "$plan" \
  --output "$output" \
  --report "$report" \
  --workers 3
