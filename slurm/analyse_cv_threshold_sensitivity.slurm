#!/bin/bash
#SBATCH --job-name=cv-threshold-qa
#SBATCH --time=02:00:00
#SBATCH --mem=120G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/cv_threshold_qa_%j.out
#SBATCH --error=logs/cv_threshold_qa_%j.err
set -euo pipefail
conda run --no-capture-output -n vic_global python tools/analyse_cv_threshold_sensitivity.py \
  --cv work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc \
  --thresholds 0 0.0001 0.001 0.005 0.01 \
  --diagnostic diagnostics/netcdf/global_vegetation_tier_qa/cv_threshold_sensitivity_2003_2022.nc \
  --report manifests/verification/global_timeseries/cv_threshold_sensitivity_2003_2022.json
