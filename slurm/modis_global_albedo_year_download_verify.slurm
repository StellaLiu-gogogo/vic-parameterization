#!/bin/bash
#SBATCH --job-name=albedo-year-dl
#SBATCH --array=0-287%16
#SBATCH --time=24:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_download_%A_%a.out
#SBATCH --error=logs/albedo_year_download_%A_%a.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
[[ "$ALBEDO_YEAR" =~ ^20(0[3-9]|1[0-9]|2[0-2])$ ]]

mapfile -t tiles < manifests/production/global_2003/tiles.txt
tile="${tiles[$SLURM_ARRAY_TASK_ID]}"
inventory="manifests/production/global_albedo_2003_2022/by_tile/MCD43A3/MCD43A3_${ALBEDO_YEAR}_${tile}_inventory.json"
report="manifests/verification/global_albedo_2003_2022/downloads/MCD43A3_${ALBEDO_YEAR}_${tile}.json"
cookie_jar="${TMPDIR:-/tmp}/earthdata_MCD43A3_${ALBEDO_YEAR}_${tile}_${SLURM_JOB_ID}.cookies"

test -s "$inventory"
if [[ -s "$report" ]]; then
  echo "Download verification report exists; skipping MCD43A3 ${ALBEDO_YEAR} ${tile}"
  exit 0
fi
touch "$cookie_jar"
chmod 600 "$cookie_jar"
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  download-year \
  --inventory "$inventory" \
  --year "$ALBEDO_YEAR" \
  --output-root cache/global_albedo_2003_2022 \
  --cookie-jar "$cookie_jar" \
  --minimum-free-gib 6000

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  verify-year \
  --inventory "$inventory" \
  --year "$ALBEDO_YEAR" \
  --output-root cache/global_albedo_2003_2022 \
  --report "$report"
