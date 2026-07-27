#!/bin/bash
#SBATCH --job-name=cont-global-mosaic
#SBATCH --array=0-1
#SBATCH --time=12:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_global_mosaic_%A_%a.out
#SBATCH --error=logs/continuous_global_mosaic_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product="${products[$SLURM_ARRAY_TASK_ID]}"
output="work/modis_regrid/global_2003/mosaic/${product}_2003_global_monthly.nc"
report="manifests/verification/global_2003/mosaic/${product}_2003_global_monthly.json"

if [[ -s "$output" && -s "$report" ]]; then
  echo "Validated output and report already exist; skipping ${product}"
  exit 0
fi
if [[ -e "$output" || -e "$report" ]]; then
  echo "Incomplete output/report pair for ${product}; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/mosaic_continuous_global_year.py \
  --input-root "work/modis_regrid/global_2003/by_tile/${product}" \
  --tiles-file manifests/production/global_2003/tiles.txt \
  --product "$product" \
  --year 2003 \
  --output "$output" \
  --report "$report"
