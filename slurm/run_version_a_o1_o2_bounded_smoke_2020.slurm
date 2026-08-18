#!/usr/bin/env bash
#SBATCH --job-name=vic_o1_o2
#SBATCH --partition=main
#SBATCH --array=1-2
#SBATCH --time=01:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/vic_o1_o2_%A_%a.out
#SBATCH --error=logs/human_impact/vic_o1_o2_%A_%a.err

set -euo pipefail

case_root="work/human_impact/option2_bounded_smoke_2020"
export LD_LIBRARY_PATH="/home/WUR/liu297/miniconda3/envs/nco_env/lib:${LD_LIBRARY_PATH:-}"
mkdir -p "${case_root}/results_union/o${SLURM_ARRAY_TASK_ID}"
mpirun -np 1 /lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC_monthly_veghist/vic/drivers/image/vic_image.exe \
  -g "${case_root}/global_o${SLURM_ARRAY_TASK_ID}.txt"
