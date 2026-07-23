#!/bin/bash
#SBATCH --job-name=albedo-multiyear-dl
#SBATCH --array=0-17
#SBATCH --time=04:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_multiyear_download_%A_%a.out
#SBATCH --error=logs/albedo_multiyear_download_%A_%a.err

set -euo pipefail

year=$((2005 + SLURM_ARRAY_TASK_ID))
inventory="manifests/production/h18v03_albedo_2004_2022/MCD43A3_${year}_h18v03_inventory.json"
output_root="cache/continuous_multiyear_h18v03"
report="manifests/verification/continuous_multiyear_h18v03/MCD43A3_${year}_h18v03_download.json"
cookie_jar="${TMPDIR:-/tmp}/earthdata_MCD43A3_${year}_${SLURM_JOB_ID}.cookies"

test -s "$inventory"
touch "$cookie_jar"
chmod 600 "$cookie_jar"
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  download-year \
  --inventory "$inventory" \
  --year "$year" \
  --output-root "$output_root" \
  --cookie-jar "$cookie_jar" \
  --minimum-free-gib 500

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  verify-year \
  --inventory "$inventory" \
  --year "$year" \
  --output-root "$output_root" \
  --report "$report"
