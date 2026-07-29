#!/bin/bash
#SBATCH --job-name=cont-multiyear-agg
#SBATCH --array=0-10943%24
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_aggregate_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_aggregate_%A_%a.err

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
download_report="manifests/verification/global_2004_2022/downloads/${product}_${year}_${tile}.json"
output="work/modis_regrid/global_2004_2022/by_tile/${product}/${product}_${year}_${tile}_monthly.nc"
report="manifests/verification/global_2004_2022/aggregation/${product}_${year}_${tile}.json"

test -s "$inventory"
test -s "$download_report"
if [[ -s "$output" && -s "$report" ]]; then
  echo "Validated aggregation output and report already exist; skipping ${product} ${year} ${tile}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete aggregation output/report pair; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/aggregate_continuous_tile_year.py \
  --inventory "$inventory" \
  --raw-root cache/global_2004_2022 \
  --mcd12-root cache/raw \
  --output "$output" \
  --report "$report" \
  --oversample 20
