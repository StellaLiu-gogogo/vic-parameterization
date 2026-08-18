#!/bin/bash -l
#SBATCH --job-name=wu_recv_smoke
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/water_use/smoke/logs/wu_recv_smoke_%j.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/water_use/smoke/logs/wu_recv_smoke_%j.err
#SBATCH --time=08:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=32
#SBATCH --cpus-per-task=1
#SBATCH --mem=300G
#SBATCH --qos=std
set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
config="${project}/work/water_use/smoke/vic_config_wateruse_receiving_smoke.txt"
vic=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/99VICWUR/vic/drivers/image/vic_image_5min.exe
module purge
module load legacy
module load slurm shared
module load mpich/gcc/64/3.1.3
module load netcdf/gcc/64/4.6.1
echo "start $(date)"
mpirun "${vic}" -g "${config}"
echo "exit=$? end $(date)"
