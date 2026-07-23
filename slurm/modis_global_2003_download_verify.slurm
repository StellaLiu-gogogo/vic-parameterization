#!/bin/bash
#SBATCH --job-name=cont-global-dl
#SBATCH --array=0-575%32
#SBATCH --time=04:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_global_download_%A_%a.out
#SBATCH --error=logs/continuous_global_download_%A_%a.err

set -euo pipefail
products=(MCD15A2H MOD13A1)
product_index=$((SLURM_ARRAY_TASK_ID / 288))
tile_index=$((SLURM_ARRAY_TASK_ID % 288))
product="${products[$product_index]}"
mapfile -t tiles < manifests/production/global_2003/tiles.txt
tile="${tiles[$tile_index]}"

inventory="manifests/production/global_2003/by_tile/${product}/${product}_2003_${tile}_inventory.json"
output_root="cache/global_2003"
report="manifests/verification/global_2003/downloads/${product}_2003_${tile}.json"
cookie_jar="${TMPDIR:-/tmp}/earthdata_${product}_${tile}_${SLURM_JOB_ID}.cookies"

test -s "$inventory"
touch "$cookie_jar"
chmod 600 "$cookie_jar"
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  download-year \
  --inventory "$inventory" \
  --year 2003 \
  --output-root "$output_root" \
  --cookie-jar "$cookie_jar" \
  --minimum-free-gib 500

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli \
  verify-year \
  --inventory "$inventory" \
  --year 2003 \
  --output-root "$output_root" \
  --report "$report"
