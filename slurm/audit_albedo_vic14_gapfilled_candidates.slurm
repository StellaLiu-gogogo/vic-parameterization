#!/bin/bash
#SBATCH --job-name=albedo-gap-audit
#SBATCH --time=2-00:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_gap_audit_%j.out
#SBATCH --error=logs/albedo_vic14_gap_audit_%j.err

set -euo pipefail
direct=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
observed_dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc
observed_static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc
fixed_dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_barren_fixed_0p2_2003_2022_domain_nogl_cv_gt_0p001.nc
fixed_static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_barren_fixed_0p2_2003_2022_domain_nogl_cv_gt_0p001.nc
cv=work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc
output=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_gapfilled_candidates_full_audit.json
if [[ -s "$output" ]]; then
  conda run -n vic_global python -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["status"] == "pass" else 2)' "$output"
  exit 0
fi
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/audit_albedo_vic14_gapfilled_candidates.py \
  --direct-dynamic "$direct" --observed-dynamic "$observed_dynamic" --observed-static "$observed_static" \
  --fixed-dynamic "$fixed_dynamic" --fixed-static "$fixed_static" --cv "$cv" --output "$output" --lat-block 24
