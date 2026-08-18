#!/bin/bash -l
#SBATCH --job-name=wu_diag_cons
#SBATCH --array=0-1
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/water_use/diag_consfrac/logs/diag_%A_%a.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/water_use/diag_consfrac/logs/diag_%A_%a.err
#SBATCH --time=04:00:00
#SBATCH --nodes=1 --ntasks=32 --cpus-per-task=1 --mem=300G --qos=std
set -euo pipefail
P=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
TAGS=(orig gt1); TAG=${TAGS[$SLURM_ARRAY_TASK_ID]}
vic=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/99VICWUR/vic/drivers/image/vic_image_5min.exe
module purge; module load legacy; module load slurm shared; module load mpich/gcc/64/3.1.3; module load netcdf/gcc/64/4.6.1
echo "=== ${TAG} start $(date) ==="
mpirun "${vic}" -g "${P}/work/water_use/diag_consfrac/config_${TAG}.txt"
echo "=== ${TAG} exit=$? end $(date) ==="
