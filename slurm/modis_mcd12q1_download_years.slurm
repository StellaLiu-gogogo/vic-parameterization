#!/bin/bash
#SBATCH --job-name=mcd12q1-download
#SBATCH --time=08:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-19%3
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/mcd12q1_download_%A_%a.out
#SBATCH --error=logs/mcd12q1_download_%A_%a.err

set -euo pipefail

year=$((2003 + SLURM_ARRAY_TASK_ID))
cookie_jar="${TMPDIR:-/tmp}/earthdata_mcd12q1_${SLURM_JOB_ID}_${SLURM_ARRAY_TASK_ID}.cookies"
touch "$cookie_jar"
chmod 600 "$cookie_jar"

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli download-year \
  --inventory manifests/MCD12Q1_061_2003_2022_nogl_inventory_v2.json \
  --year "$year" \
  --output-root cache/raw \
  --cookie-jar "$cookie_jar" \
  --minimum-free-gib 20
