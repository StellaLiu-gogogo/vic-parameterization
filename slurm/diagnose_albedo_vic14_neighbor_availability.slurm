#!/bin/bash
#SBATCH --job-name=albedo-neighbor-qa
#SBATCH --time=2-00:00:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=8
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_neighbor_qa_%j.out
#SBATCH --error=logs/albedo_vic14_neighbor_qa_%j.err

set -euo pipefail
dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_support_weighted_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
cv=work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc
output=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_neighbor_availability_2003_2022.json
if [[ -s "$output" ]]; then exit 0; fi
[[ -s "$dynamic" && -s "$static" && -s "$cv" ]] || { echo "missing diagnosis input" >&2; exit 1; }
export OMP_NUM_THREADS="$SLURM_CPUS_PER_TASK"
conda run --no-capture-output -n vic_global python tools/diagnose_albedo_vic14_neighbor_availability.py \
  --dynamic "$dynamic" --static "$static" --cv "$cv" --output "$output"
