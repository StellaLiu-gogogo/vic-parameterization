#!/bin/bash
#SBATCH --job-name=veg-gap-candidate
#SBATCH --array=0-5
#SBATCH --time=72:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/vegetation_gapfill_candidate_%A_%a.out
#SBATCH --error=logs/vegetation_gapfill_candidate_%A_%a.err

set -euo pipefail

products=(lai lai ndvi ndvi fcanopy fcanopy)
tiers=(strict usable strict usable strict usable)
product="${products[$SLURM_ARRAY_TASK_ID]}"
tier="${tiers[$SLURM_ARRAY_TASK_ID]}"

case "$product" in
  lai) stem=MCD15A2H ;;
  ndvi) stem=MOD13A1 ;;
  fcanopy) stem=fcanopy ;;
esac

dynamic="work/modis_regrid/global_timeseries/${stem}_dynamic_monthly_2003_2022.nc"
static="work/modis_regrid/global_timeseries/${stem}_static_climatology_2003_2022.nc"
cv="work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc"
output="work/modis_regrid/global_timeseries/gapfill_candidates/${product}_${tier}_dynamic_2003_2022_cv_gt_0.nc"
manifest="manifests/verification/global_timeseries/gapfill_candidate_${product}_${tier}_cv_gt_0.json"

test -s "$dynamic"
test -s "$static"
test -s "$cv"
if [[ -s "$output" && -s "$manifest" ]]; then
  echo "Candidate exists; skipping ${product} ${tier}"
  exit 0
fi
if [[ -e "$output" || -e "$manifest" ]]; then
  echo "Incomplete candidate pair; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/gapfill_global_vegetation.py \
  --dynamic "$dynamic" \
  --static "$static" \
  --dynamic-cv "$cv" \
  --product "$product" \
  --tier "$tier" \
  --cv-threshold 0 \
  --output "$output" \
  --manifest "$manifest"
