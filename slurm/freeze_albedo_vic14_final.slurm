#!/bin/bash
#SBATCH --job-name=albedo-final-freeze
#SBATCH --time=06:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_final_freeze_%j.out
#SBATCH --error=logs/albedo_vic14_final_freeze_%j.err
set -euo pipefail
python=tools/freeze_albedo_vic14_final.py
conda run --no-capture-output -n vic_global python "$python" \
  --dynamic-source outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --static-source outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --dynamic-output outputs/vegetation/final_vic14/albedo_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc \
  --static-output outputs/vegetation/final_vic14/albedo_VIC14_static_climatology_2003_2022_domain_nogl.nc \
  --audit manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_gapfilled_candidates_full_audit.json \
  --figures manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_MODIS_barren_acceptance_figure_inventory.json \
  --supplemental-figures manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_MODIS_barren_supplemental_figure_inventory.json \
  --report manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_final_2003_2022.json
