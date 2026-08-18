#!/usr/bin/env bash
#SBATCH --job-name=vic_o2_5yr
#SBATCH --partition=main
#SBATCH --array=1-2
#SBATCH --time=02:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/vic_o2_5yr_%A_%a.out
#SBATCH --error=logs/human_impact/vic_o2_5yr_%A_%a.err

set -euo pipefail

case_root="work/human_impact/option2_regional_smoke_2018_2022"
export LD_LIBRARY_PATH="/home/WUR/liu297/miniconda3/envs/nco_env/lib:${LD_LIBRARY_PATH:-}"
mpirun -np 1 /lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC_monthly_veghist/vic/drivers/image/vic_image.exe \
  -g "${case_root}/global_o${SLURM_ARRAY_TASK_ID}.txt"
