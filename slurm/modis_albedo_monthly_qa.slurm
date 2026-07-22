#!/bin/bash
#SBATCH --job-name=alb-month-qa
#SBATCH --array=0-1
#SBATCH --time=02:00:00
#SBATCH --mem=12G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_monthly_qa_%A_%a.out
#SBATCH --error=logs/albedo_monthly_qa_%A_%a.err

set -euo pipefail
tiles=(h17v00 h21v06)
tile="${tiles[$SLURM_ARRAY_TASK_ID]}"
stem="albedo_July2003_${tile}_os20"
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/compare_albedo_monthly.py \
  --tile "$tile" \
  --raw-root cache/qa_albedo_july2003 \
  --mcd12-root cache/raw \
  --output "work/modis_regrid/qa_albedo_monthly/${stem}.nc" \
  --map "diagnostics/maps/qa_albedo_monthly/${stem}.png" \
  --report "manifests/verification/qa_albedo_monthly/${stem}.json" \
  --oversample 20
