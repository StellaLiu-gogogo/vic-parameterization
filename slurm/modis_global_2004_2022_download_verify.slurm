#!/bin/bash
#SBATCH --job-name=cont-multiyear-dl
#SBATCH --array=0-10943%32
#SBATCH --time=04:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_download_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_download_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
years_per_product=19
tiles_per_year=288
tasks_per_product=$((years_per_product * tiles_per_year))
product_index=$((SLURM_ARRAY_TASK_ID / tasks_per_product))
remainder=$((SLURM_ARRAY_TASK_ID % tasks_per_product))
year_index=$((remainder / tiles_per_year))
tile_index=$((remainder % tiles_per_year))
product="${products[$product_index]}"
year=$((2004 + year_index))
mapfile -t tiles < manifests/production/global_2003/tiles.txt
tile="${tiles[$tile_index]}"

inventory="manifests/production/global_2004_2022/by_tile/${product}/${product}_${year}_${tile}_inventory.json"
output_root="cache/global_2004_2022"
report="manifests/verification/global_2004_2022/downloads/${product}_${year}_${tile}.json"
cookie_jar="${TMPDIR:-/tmp}/earthdata_${product}_${year}_${tile}_${SLURM_JOB_ID}.cookies"

test -s "$inventory"
if [[ -s "$report" ]]; then
  echo "Download verification report already exists; skipping ${product} ${year} ${tile}"
  exit 0
fi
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
