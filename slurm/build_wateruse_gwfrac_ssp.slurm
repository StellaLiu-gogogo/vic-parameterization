#!/bin/bash
#SBATCH --job-name=wu-gwf-ssp
#SBATCH --array=0-3
#SBATCH --time=02:00:00
#SBATCH --mem=24G
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_gwfrac_ssp_%A_%a.out
#SBATCH --error=logs/wateruse_gwfrac_ssp_%A_%a.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
S=(domestic industrial irrigation livestock)
conda run --no-capture-output -n vic_global python -u \
  tools/build_wateruse_gwfrac.py --sector "${S[$SLURM_ARRAY_TASK_ID]}" --years $(seq 2022 2100)
