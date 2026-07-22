#!/bin/bash
#SBATCH --job-name=mcd12q1-annual
#SBATCH --time=12:00:00
#SBATCH --mem=12G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-19%1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/mcd12q1_annual_%A_%a.out
#SBATCH --error=logs/mcd12q1_annual_%A_%a.err

set -euo pipefail

year=$((2003 + SLURM_ARRAY_TASK_ID))
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python -m vic_parameter.modis.annual_cli \
  --inventory manifests/MCD12Q1_061_2003_2022_nogl_inventory_v2.json \
  --year "$year" \
  --raw-root cache/raw \
  --output "work/modis_regrid/annual_v2/MCD12Q1_LC_Type2_${year}_os40_v2.nc" \
  --map "diagnostics/maps/annual_v2/MCD12Q1_LC_Type2_${year}_os40_v2.png" \
  --report "manifests/verification/MCD12Q1_LC_Type2_${year}_os40_v2.json" \
  --oversample 40
