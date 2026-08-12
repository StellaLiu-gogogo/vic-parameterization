#!/bin/bash
#SBATCH --job-name=albedo-gap-build
#SBATCH --time=4-00:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=8
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_gap_build_%j.out
#SBATCH --error=logs/albedo_vic14_gap_build_%j.err

set -euo pipefail
direct_dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
direct_static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_support_weighted_direct_2003_2022_domain_nogl_cv_gt_0p001.nc
cv=work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc
observed_dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc
observed_static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc
fixed_dynamic=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_barren_fixed_0p2_2003_2022_domain_nogl_cv_gt_0p001.nc
fixed_static=outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_barren_fixed_0p2_2003_2022_domain_nogl_cv_gt_0p001.nc
report=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_gapfilled_candidates_2003_2022.json

if [[ -s "$observed_dynamic" && -s "$observed_static" && -s "$fixed_dynamic" && -s "$fixed_static" && -s "$report" ]]; then exit 0; fi
for path in "$observed_dynamic" "$observed_static" "$fixed_dynamic" "$fixed_static" "$report"; do
  [[ ! -e "$path" ]] || { echo "incomplete candidate set; refusing overwrite: $path" >&2; exit 1; }
done
export PYTHONPATH=src
export OMP_NUM_THREADS="$SLURM_CPUS_PER_TASK"
conda run --no-capture-output -n vic_global python tools/build_albedo_vic14_gapfilled_candidates.py \
  --direct-dynamic "$direct_dynamic" --direct-static "$direct_static" --cv "$cv" \
  --observed-dynamic "$observed_dynamic" --observed-static "$observed_static" \
  --fixed-dynamic "$fixed_dynamic" --fixed-static "$fixed_static" --report "$report"
