#!/bin/bash
#SBATCH --job-name=wu-pop
#SBATCH --array=1979-2020%8
#SBATCH --time=03:00:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_pop_%A_%a.out
#SBATCH --error=logs/wateruse_pop_%A_%a.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
conda run --no-capture-output -n vic_global python -u \
  tools/build_wateruse_population_5min.py --year ${SLURM_ARRAY_TASK_ID}
