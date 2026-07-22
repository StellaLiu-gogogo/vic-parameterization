#!/bin/bash
#SBATCH --job-name=alb-month-v01
#SBATCH --time=01:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_monthly_h17v01_qa_%j.out
#SBATCH --error=logs/albedo_monthly_h17v01_qa_%j.err

set -euo pipefail
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/compare_albedo_monthly.py \
  --tile h17v01 \
  --raw-root cache/qa_albedo_july2003 \
  --mcd12-root cache/raw \
  --output work/modis_regrid/qa_albedo_monthly/albedo_July2003_h17v01_os20.nc \
  --map diagnostics/maps/qa_albedo_monthly/albedo_July2003_h17v01_os20.png \
  --report manifests/verification/qa_albedo_monthly/albedo_July2003_h17v01_os20.json \
  --oversample 20
