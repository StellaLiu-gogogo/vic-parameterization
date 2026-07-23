#!/bin/bash
#SBATCH --job-name=cont-multiyear-dl
#SBATCH --array=0-37%4
#SBATCH --time=04:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_download_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_download_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product_index=$((SLURM_ARRAY_TASK_ID / 19))
year_offset=$((SLURM_ARRAY_TASK_ID % 19))
product="${products[$product_index]}"
year=$((2004 + year_offset))
inventory="manifests/production/h18v03_2004_2022/${product}_${year}_h18v03_inventory.json"
output_root="cache/continuous_multiyear_h18v03"
report="manifests/verification/continuous_multiyear_h18v03/${product}_${year}_h18v03_download.json"
cookie_jar="${TMPDIR:-/tmp}/earthdata_${product}_${year}_${SLURM_JOB_ID}.cookies"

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
