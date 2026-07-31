#!/bin/bash
#SBATCH --job-name=veg-gap-hybrid
#SBATCH --array=0-2
#SBATCH --time=04:00:00
#SBATCH --mem=180G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/vegetation_gapfill_hybrid_%A_%a.out
#SBATCH --error=logs/vegetation_gapfill_hybrid_%A_%a.err

set -euo pipefail
cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
export PYTHONPATH=src

products=(lai ndvi fcanopy)
product=${products[$SLURM_ARRAY_TASK_ID]}
case "$product" in
  lai) stem=MCD15A2H ;;
  ndvi) stem=MOD13A1 ;;
  fcanopy) stem=fcanopy ;;
esac

conda run --no-capture-output -n vic_global python tools/gapfill_global_vegetation.py \
  --dynamic "work/modis_regrid/global_timeseries/${stem}_dynamic_monthly_2003_2022.nc" \
  --static "work/modis_regrid/global_timeseries/${stem}_static_climatology_2003_2022.nc" \
  --dynamic-cv work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc \
  --product "$product" --tier hybrid --cv-threshold 0 \
  --output "work/modis_regrid/global_timeseries/gapfill_candidates/${product}_hybrid_dynamic_2003_2022_cv_gt_0.nc" \
  --manifest "manifests/verification/global_timeseries/gapfill_candidate_${product}_hybrid_cv_gt_0.json"
