#!/bin/bash
#SBATCH --job-name=albedo-vic14-direct
#SBATCH --time=2-00:00:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_direct_%j.out
#SBATCH --error=logs/albedo_vic14_direct_%j.err

set -euo pipefail
dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_support_weighted_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
report=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_direct_2003_2022.json
if [[ -s "$dynamic" && -s "$static" && -s "$report" ]]; then exit 0; fi
if [[ -e "$dynamic" || -e "$static" || -e "$report" ]]; then
  echo "Incomplete candidate set; refusing overwrite" >&2; exit 1
fi
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/build_albedo_vic14_direct_candidates.py \
  --annual-pattern 'work/modis_regrid/global_albedo_2003_2022/mosaic/MCD43A3_{year}_global_monthly.nc' \
  --cv work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --dynamic-output "$dynamic" --static-output "$static" --report "$report" --lat-block 24
