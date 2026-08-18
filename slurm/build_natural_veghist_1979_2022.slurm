#!/bin/bash
#SBATCH --job-name=nat-veghist
#SBATCH --partition=main
#SBATCH --time=24:00:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=1
#SBATCH --array=1979-2022%6
#SBATCH --output=logs/natural_veghist/%A_%a.out
#SBATCH --error=logs/natural_veghist/%A_%a.err

set -euo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "$PROJECT"
mkdir -p logs/natural_veghist outputs/natural/veghist_daily_barren_fallback_v1
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

PYTHON=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python
"$PYTHON" tools/build_natural_veghist_year.py \
  --year "$SLURM_ARRAY_TASK_ID" \
  --output "outputs/natural/veghist_daily_barren_fallback_v1/natural_veghist_barren_fallback_v1_${SLURM_ARRAY_TASK_ID}.nc"
