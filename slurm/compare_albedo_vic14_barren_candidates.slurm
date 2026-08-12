#!/bin/bash
#SBATCH --job-name=albedo-barren-compare
#SBATCH --time=2-00:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_barren_compare_%j.out
#SBATCH --error=logs/albedo_vic14_barren_compare_%j.err

set -euo pipefail
observed_dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc
observed_static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc
fixed_dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_barren_fixed_0p2_2003_2022_domain_nogl_cv_gt_0p001.nc
cv=work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc
report=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_barren_MODIS_vs_fixed_0p2_2003_2022.json
diagnostic=work/modis_regrid/global_albedo_2003_2022/qa/albedo_wsa_VIC14_barren_MODIS_vs_fixed_0p2_2003_2022.nc
if [[ -s "$report" && -s "$diagnostic" ]]; then exit 0; fi
if [[ -e "$report" || -e "$diagnostic" ]]; then echo "incomplete comparison; refusing overwrite" >&2; exit 1; fi
conda run --no-capture-output -n vic_global python tools/compare_albedo_vic14_barren_candidates.py \
  --observed-dynamic "$observed_dynamic" --fixed-dynamic "$fixed_dynamic" --observed-static "$observed_static" \
  --cv "$cv" --report "$report" --diagnostic "$diagnostic" --lat-block 24
