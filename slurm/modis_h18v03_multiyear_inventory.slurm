#!/bin/bash
#SBATCH --job-name=cont-multiyear-inv
#SBATCH --array=0-37%6
#SBATCH --time=02:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=3
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_inventory_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_inventory_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product_index=$((SLURM_ARRAY_TASK_ID / 19))
year_offset=$((SLURM_ARRAY_TASK_ID % 19))
product="${products[$product_index]}"
year=$((2004 + year_offset))
destination="manifests/production/h18v03_2004_2022/${product}_${year}_h18v03_inventory.json"
extra_args=()
if [[ "$product" == "MCD15A2H" && "$year" == "2022" ]]; then
  extra_args+=(--allow-missing-doy 97 --allow-missing-doy 289)
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/build_product_year_inventory_by_month.py \
  --product "$product" \
  --tile h18v03 \
  --year "$year" \
  --output "$destination" \
  --workers 3 \
  "${extra_args[@]}"
