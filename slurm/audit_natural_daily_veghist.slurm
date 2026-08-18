#!/bin/bash
#SBATCH --job-name=qa-nat-veghist
#SBATCH --partition=main
#SBATCH --time=04:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/natural_veghist/audit_%j.out
#SBATCH --error=logs/natural_veghist/audit_%j.err

set -euo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "$PROJECT"
mkdir -p manifests/verification/vegetation_history logs/natural_veghist
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

/home/WUR/liu297/miniconda3/envs/vic_global/bin/python -u tools/audit_natural_daily_veghist.py \
  --root outputs/natural/veghist_daily_barren_fallback_v1 \
  --dynamic-cv outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc \
  --static-cv outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc \
  --vegetation-root outputs/vegetation/final_vic14 \
  --output manifests/verification/vegetation_history/natural_veghist_daily_barren_fallback_v1_sample_audit.json
