#!/bin/bash
#SBATCH --job-name=cont-global-agg
#SBATCH --array=0-575%24
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_global_aggregate_%A_%a.out
#SBATCH --error=logs/continuous_global_aggregate_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product_index=$((SLURM_ARRAY_TASK_ID / 288))
tile_index=$((SLURM_ARRAY_TASK_ID % 288))
product="${products[$product_index]}"
mapfile -t tiles < manifests/production/global_2003/tiles.txt
tile="${tiles[$tile_index]}"

inventory="manifests/production/global_2003/by_tile/${product}/${product}_2003_${tile}_inventory.json"
output="work/modis_regrid/global_2003/by_tile/${product}/${product}_2003_${tile}_monthly.nc"
report="manifests/verification/global_2003/aggregation/${product}_2003_${tile}.json"

test -s "$inventory"
if [[ -s "$output" && -s "$report" ]]; then
  echo "Validated output and report already exist; skipping ${product} ${tile}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete output/report pair for ${product} ${tile}; refusing to overwrite" >&2
  exit 1
fi
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python tools/aggregate_continuous_tile_year.py \
  --inventory "$inventory" \
  --raw-root cache/global_2003 \
  --mcd12-root cache/raw \
  --output "$output" \
  --report "$report" \
  --oversample 20
