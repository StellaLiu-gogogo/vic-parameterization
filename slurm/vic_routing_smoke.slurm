#!/bin/bash
#SBATCH --job-name=vic_route_smoke
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/smoke/logs/vic_route_smoke_%A_%a.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/smoke/logs/vic_route_smoke_%A_%a.err
#SBATCH --array=0-2
#SBATCH --time=04:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=8
#SBATCH --cpus-per-task=1
#SBATCH --mem=300G
#SBATCH --qos=std

# Jobs submitted through a non-interactive SSH session do not inherit the
# shell function that initializes Lmod.
source /shared/apps/lmod/lmod/init/bash
set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
smoke_root="${project}/work/routing/smoke"
labels=(baseline dateline6 dateline6_slope1e-5)
label="${labels[$SLURM_ARRAY_TASK_ID]}"
config="${smoke_root}/audited_config_2010_${label}.txt"
vic=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/99VICWUR/vic/drivers/image/vic_image_5min.exe

module purge
module load legacy
module load slurm shared
module load mpich/gcc/64/3.1.3
module load netcdf/gcc/64/4.6.1
export OMP_NUM_THREADS=1
cd "$project"

conda run -n vic_global python tools/audit_vic_routing_smoke.py \
    --config "$config" \
    --allowed-root "$smoke_root"
test -x "$vic"
mkdir -p "${smoke_root}/2010_${label}/results" "${smoke_root}/2010_${label}/state"

echo "label=${label}"
echo "binary=${vic}"
sha256sum "$vic"
cd "$smoke_root"
mpirun -np "$SLURM_NTASKS" "$vic" -g "$config"
