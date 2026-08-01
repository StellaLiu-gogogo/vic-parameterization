#!/bin/bash
#SBATCH --job-name=cv-vic14-final
#SBATCH --time=04:00:00
#SBATCH --mem=120G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/cv_final_001_%j.out
#SBATCH --error=logs/cv_final_001_%j.err
set -euo pipefail
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/remap_cv_lctype2_to_vic14.py \
  --dynamic work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc \
  --static work/modis_regrid/cv/MCD12Q1_Cv_static_2003_2022.nc \
  --domain /lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc \
  --threshold 0.001 \
  --dynamic-output work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --static-output work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --manifest manifests/verification/global_timeseries/cv_vic14_domain_nogl_final_threshold_0p001.json
