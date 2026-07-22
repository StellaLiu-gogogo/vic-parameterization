#!/bin/bash
#SBATCH --job-name=modis-dl
#SBATCH --time=04:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-0%4
#SBATCH --output=logs/modis_download_%A_%a.out
#SBATCH --error=logs/modis_download_%A_%a.err

set -euo pipefail

: "${MODIS_INVENTORY:?Set MODIS_INVENTORY to a frozen JSON inventory}"
: "${MODIS_OUTPUT_DIR:?Set MODIS_OUTPUT_DIR to a cache directory}"
: "${MODIS_COOKIE_JAR:?Set MODIS_COOKIE_JAR to a private cookie file}"

export PYTHONPATH="${SLURM_SUBMIT_DIR}/src"
conda run -n vic_global python -m vic_parameter.modis.cli download-one \
  --inventory "${MODIS_INVENTORY}" \
  --index "${SLURM_ARRAY_TASK_ID}" \
  --output-dir "${MODIS_OUTPUT_DIR}" \
  --cookie-jar "${MODIS_COOKIE_JAR}"
