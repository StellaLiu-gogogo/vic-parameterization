#!/bin/bash
#SBATCH --job-name=vic_snowband
#SBATCH --time=06:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/snowbands_%j.out
#SBATCH --error=logs/snowbands_%j.err

set -euo pipefail

PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
DEM=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/05Elevation/input/hyd_glo_dem_30s.tif
DOMAIN=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
OUTPUT="${PROJECT}/outputs/snowbands/snowbands_hydrosheds_5min_nogl.nc"
REPORT="${PROJECT}/manifests/verification/snowbands/snowbands_hydrosheds_5min_nogl.json"
QA_REPORT="${PROJECT}/manifests/verification/snowbands/snowbands_hydrosheds_5min_nogl_qa.json"
QA_FIGURE="${PROJECT}/figures/snowbands/snowbands_hydrosheds_5min_nogl_qa.png"

cd "${PROJECT}"
mkdir -p logs
export PYTHONPATH=src

conda run -n vic_global python tools/build_snowbands.py \
  --dem "${DEM}" \
  --domain "${DOMAIN}" \
  --output "${OUTPUT}" \
  --report "${REPORT}" \
  --band-width-m 1000 \
  --max-bands 8 \
  --compression-level 4

conda run -n vic_global python tools/qa_snowbands.py \
  --input "${OUTPUT}" \
  --domain "${DOMAIN}" \
  --report "${QA_REPORT}" \
  --figure "${QA_FIGURE}"
