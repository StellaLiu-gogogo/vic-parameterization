#!/bin/bash
#SBATCH --job-name=albedo-vic14-audit
#SBATCH --time=1-00:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_audit_%j.out
#SBATCH --error=logs/albedo_vic14_audit_%j.err

set -euo pipefail
dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_support_weighted_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
cv=work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc
report=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_direct_2003_2022_full_audit.json

if [[ -s "$report" ]]; then
  conda run -n vic_global python -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["status"] == "pass" else 2)' "$report"
  exit 0
fi
[[ -s "$dynamic" && -s "$static" && -s "$cv" ]] || { echo "missing audit input" >&2; exit 1; }
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/audit_albedo_vic14_direct_candidates.py \
  --dynamic "$dynamic" --static "$static" --cv "$cv" --output "$report" --lat-block 24
