#!/bin/bash
#SBATCH --job-name=wu-livestock
#SBATCH --time=04:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_livestock_%j.out
#SBATCH --error=logs/wateruse_livestock_%j.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
conda run --no-capture-output -n vic_global python -u \
  tools/build_wateruse_livestock_demand.py \
  --years $(seq 1979 2100) \
  --outdir work/water_use/livestock \
  --qa qa/water_use/livestock_downscaling_1979_2100.json
