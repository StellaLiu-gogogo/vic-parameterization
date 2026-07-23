#!/bin/bash
#SBATCH --job-name=cont-global-inv
#SBATCH --array=0-1
#SBATCH --time=02:00:00
#SBATCH --mem=4G
#SBATCH --cpus-per-task=3
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_global_inventory_%A_%a.out
#SBATCH --error=logs/continuous_global_inventory_%A_%a.err

set -euo pipefail
products=(MCD15A2H MOD13A1)
product="${products[$SLURM_ARRAY_TASK_ID]}"
plan="manifests/production/${product}_2003_2022_tile_month_plan.json"

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/build_global_continuous_inventory.py \
  --product "$product" \
  --year 2003 \
  --plan "$plan" \
  --output "manifests/production/global_2003/${product}_2003_288tiles_inventory.json" \
  --report "manifests/verification/global_2003/${product}_2003_288tiles_inventory.json" \
  --workers 3
