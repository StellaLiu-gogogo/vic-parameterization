#!/bin/bash
#SBATCH --job-name=albedo-global-split
#SBATCH --time=00:30:00
#SBATCH --mem=6G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_global_split_%j.out
#SBATCH --error=logs/albedo_global_split_%j.err

set -euo pipefail

inventory_args=()
for year in $(seq 2003 2022); do
  inventory="manifests/production/global_albedo_2003_2022/by_year/MCD43A3_${year}_288tiles_inventory.json"
  test -s "$inventory"
  inventory_args+=(--inventory "$inventory")
done

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/split_global_inventory_by_tile.py \
  "${inventory_args[@]}" \
  --output-dir manifests/production/global_albedo_2003_2022/by_tile \
  --tile-list manifests/production/global_2003/tiles.txt
