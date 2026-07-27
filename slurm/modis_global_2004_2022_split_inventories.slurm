#!/bin/bash
#SBATCH --job-name=cont-multiyear-split
#SBATCH --time=00:30:00
#SBATCH --mem=4G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_split_%j.out
#SBATCH --error=logs/continuous_multiyear_split_%j.err

set -euo pipefail

inventory_args=()
for product in MCD15A2H MOD13A1; do
  for year in $(seq 2004 2022); do
    inventory="manifests/production/global_2004_2022/by_year/${product}_${year}_288tiles_inventory.json"
    test -s "$inventory"
    inventory_args+=(--inventory "$inventory")
  done
done

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/split_global_inventory_by_tile.py \
  "${inventory_args[@]}" \
  --output-dir manifests/production/global_2004_2022/by_tile \
  --tile-list manifests/production/global_2003/tiles.txt
