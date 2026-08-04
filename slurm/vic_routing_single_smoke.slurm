#!/bin/bash -l
#SBATCH --job-name=vic_route_one
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/smoke/logs/vic_route_one_%j.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/smoke/logs/vic_route_one_%j.err
#SBATCH --time=04:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=8
#SBATCH --cpus-per-task=1
#SBATCH --mem=300G
#SBATCH --qos=std

set -euo pipefail
: "${ROUTING_SMOKE_CONFIG:?set isolated audited smoke config}"
: "${ROUTING_SMOKE_RUN_DIR:?set isolated run directory}"

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
smoke_root="${project}/work/routing/smoke"
vic=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/99VICWUR/vic/drivers/image/vic_image_5min.exe

module purge
module load legacy
module load slurm shared
module load mpich/gcc/64/3.1.3
module load netcdf/gcc/64/4.6.1
export OMP_NUM_THREADS=1
cd "$project"
conda run -n vic_global python tools/audit_vic_routing_smoke.py \
  --config "$ROUTING_SMOKE_CONFIG" --allowed-root "$smoke_root"
test -x "$vic"
mkdir -p "$ROUTING_SMOKE_RUN_DIR/results" "$ROUTING_SMOKE_RUN_DIR/state"
cd "$smoke_root"
mpirun -np "$SLURM_NTASKS" "$vic" -g "$ROUTING_SMOKE_CONFIG"
