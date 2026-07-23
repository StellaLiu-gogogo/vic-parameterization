#!/bin/bash
#SBATCH --job-name=albedo-year-dl
#SBATCH --time=04:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_download_%j.out
#SBATCH --error=logs/albedo_year_download_%j.err

set -euo pipefail

: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
if (( ALBEDO_YEAR < 2004 || ALBEDO_YEAR > 2022 )); then
  echo "ALBEDO_YEAR must be between 2004 and 2022" >&2
  exit 2
fi

inventory="manifests/production/h18v03_albedo_2004_2022/MCD43A3_${ALBEDO_YEAR}_h18v03_inventory.json"
output_root="cache/continuous_multiyear_h18v03"
report="manifests/verification/continuous_multiyear_h18v03/MCD43A3_${ALBEDO_YEAR}_h18v03_download.json"
cookie_jar="${TMPDIR:-/tmp}/earthdata_MCD43A3_${ALBEDO_YEAR}_${SLURM_JOB_ID}.cookies"

test -s "$inventory"
touch "$cookie_jar"
chmod 600 "$cookie_jar"
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  download-year \
  --inventory "$inventory" \
  --year "$ALBEDO_YEAR" \
  --output-root "$output_root" \
  --cookie-jar "$cookie_jar" \
  --minimum-free-gib 500

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  verify-year \
  --inventory "$inventory" \
  --year "$ALBEDO_YEAR" \
  --output-root "$output_root" \
  --report "$report"
