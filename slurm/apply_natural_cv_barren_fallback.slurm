#!/bin/bash
#SBATCH --job-name=cv-bare-fallback
#SBATCH --partition=main
#SBATCH --time=02:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/cv_barren_fallback/%j.out
#SBATCH --error=logs/cv_barren_fallback/%j.err

set -euo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "$PROJECT"
mkdir -p logs/cv_barren_fallback outputs/natural/cv manifests/verification/cv
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

/home/WUR/liu297/miniconda3/envs/vic_global/bin/python tools/apply_natural_cv_barren_fallback.py \
  --dynamic work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --static work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --domain /lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc \
  --dynamic-output outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc \
  --static-output outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc \
  --manifest manifests/verification/cv/MCD12Q1_LC_Type2_Cv_VIC14_barren_fallback_v1.json
