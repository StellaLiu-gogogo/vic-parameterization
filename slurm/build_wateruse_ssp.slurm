#!/bin/bash
#SBATCH --job-name=wu-ssp
#SBATCH --array=0-3
#SBATCH --time=04:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_ssp_%A_%a.out
#SBATCH --error=logs/wateruse_ssp_%A_%a.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
COMBOS=("domestic ssp126" "domestic ssp370" "industrial ssp126" "industrial ssp370")
read -r S E <<< "${COMBOS[$SLURM_ARRAY_TASK_ID]}"
conda run --no-capture-output -n vic_global python -u \
  tools/build_wateruse_sector_demand.py --sector "$S" --experiment "$E" \
  --proxy-year 2020 --years $(seq 2022 2100) \
  --qa qa/water_use/${S}_${E}_downscaling_2022_2100.json
