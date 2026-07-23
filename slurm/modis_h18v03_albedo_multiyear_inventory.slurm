#!/bin/bash
#SBATCH --job-name=albedo-multiyear-inv
#SBATCH --array=0-18%6
#SBATCH --time=02:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=3
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_multiyear_inventory_%A_%a.out
#SBATCH --error=logs/albedo_multiyear_inventory_%A_%a.err

set -euo pipefail

year=$((2004 + SLURM_ARRAY_TASK_ID))
destination="manifests/production/h18v03_albedo_2004_2022/MCD43A3_${year}_h18v03_inventory.json"
extra_args=()
if (( year == 2022 )); then
  extra_args+=(--allow-missing-doy 355)
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/build_product_year_inventory_by_month.py \
  --product MCD43A3 \
  --tile h18v03 \
  --year "$year" \
  --output "$destination" \
  --workers 3 \
  "${extra_args[@]}"
