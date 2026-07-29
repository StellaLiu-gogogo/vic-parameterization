#!/bin/bash
#SBATCH --job-name=albedo-dl-audit
#SBATCH --time=02:00:00
#SBATCH --mem=4G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_download_audit_%j.out
#SBATCH --error=logs/albedo_download_audit_%j.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python \
  tools/audit_albedo_year_downloads.py \
  --year "$ALBEDO_YEAR" \
  --tiles-file manifests/production/global_2003/tiles.txt \
  --inventory-root manifests/production/global_albedo_2003_2022/by_tile/MCD43A3 \
  --raw-root cache/global_albedo_2003_2022 \
  --report-root manifests/verification/global_albedo_2003_2022/downloads \
  --output "manifests/verification/global_albedo_2003_2022/downloads/MCD43A3_${ALBEDO_YEAR}_all_tiles_audit.json"
