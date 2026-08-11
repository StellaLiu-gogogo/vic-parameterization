#!/bin/bash
#SBATCH --job-name=albedo-gap-diagnose
#SBATCH --time=1-00:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_gap_diagnose_%j.out
#SBATCH --error=logs/albedo_vic14_gap_diagnose_%j.err

set -euo pipefail
dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_support_weighted_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
cv=work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc
report=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_gapfill_diagnosis_2003_2022.json
map=work/modis_regrid/global_albedo_2003_2022/qa/albedo_wsa_VIC14_gapfill_diagnosis_2003_2022.nc

if [[ -s "$report" && -s "$map" ]]; then exit 0; fi
if [[ -e "$report" || -e "$map" ]]; then echo "incomplete diagnosis; refusing overwrite" >&2; exit 1; fi
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/diagnose_albedo_vic14_gapfill.py \
  --dynamic "$dynamic" --static "$static" --cv "$cv" --report "$report" --map "$map" --lat-block 24
