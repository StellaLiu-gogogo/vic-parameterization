#!/bin/bash
#SBATCH --job-name=wu-sector
#SBATCH --array=0-1
#SBATCH --time=04:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_sector_%A_%a.out
#SBATCH --error=logs/wateruse_sector_%A_%a.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
SECTORS=(domestic industrial)
S=${SECTORS[$SLURM_ARRAY_TASK_ID]}
conda run --no-capture-output -n vic_global python -u \
  tools/build_wateruse_sector_demand.py --sector "$S" --years $(seq 1979 2021) \
  --qa qa/water_use/${S}_downscaling_1979_2021.json
