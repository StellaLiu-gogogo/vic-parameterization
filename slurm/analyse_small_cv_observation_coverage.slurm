#!/bin/bash
#SBATCH --job-name=small-cv-cover
#SBATCH --array=0-1
#SBATCH --time=04:00:00
#SBATCH --mem=90G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/small_cv_coverage_%A_%a.out
#SBATCH --error=logs/small_cv_coverage_%A_%a.err
set -euo pipefail
products=(lai ndvi); stems=(MCD15A2H MOD13A1)
product=${products[$SLURM_ARRAY_TASK_ID]}; stem=${stems[$SLURM_ARRAY_TASK_ID]}
conda run --no-capture-output -n vic_global python tools/analyse_small_cv_observation_coverage.py \
  --cv work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc \
  --dynamic "work/modis_regrid/global_timeseries/${stem}_dynamic_monthly_2003_2022.nc" \
  --product "$product" \
  --report "manifests/verification/global_timeseries/${product}_small_cv_observation_coverage_2003_2022.json"
