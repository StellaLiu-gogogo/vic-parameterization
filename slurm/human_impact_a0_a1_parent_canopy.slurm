#!/bin/bash
#SBATCH --job-name=hi_crop_canopy
#SBATCH --partition=main
#SBATCH --time=24:00:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=16
#SBATCH --output=logs/human_impact/a0_a1_parent_canopy_%j.out
#SBATCH --error=logs/human_impact/a0_a1_parent_canopy_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
CONDA=/home/WUR/liu297/miniconda3/condabin/conda

COMMON=(
  --lai-dynamic outputs/vegetation/final_vic14/lai_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc
  --lai-static outputs/vegetation/final_vic14/lai_VIC14_static_climatology_2003_2022_domain_nogl.nc
  --fcanopy-dynamic outputs/vegetation/final_vic14/fcanopy_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc
  --fcanopy-static outputs/vegetation/final_vic14/fcanopy_VIC14_static_climatology_2003_2022_domain_nogl.nc
  --albedo-dynamic outputs/vegetation/final_vic14/albedo_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc
  --albedo-static outputs/vegetation/final_vic14/albedo_VIC14_static_climatology_2003_2022_domain_nogl.nc
  --candidate-pattern 'work/human_impact/cropland_reconciliation/annual_candidate_L_v2/MODIS_MIRCA_v2_candidate_L_{year}_VIC14_domain_nogl.nc'
)

mkdir -p logs/human_impact work/human_impact/crop_canopy manifests/human_impact/crop_canopy

"$CONDA" run --no-capture-output -n vic_global python tools/audit_candidate_l_canopy_coverage.py \
  "${COMMON[@]}" \
  --output work/human_impact/crop_canopy/CandidateL_v2_crop_canopy_A0_coverage_2003_2022.nc \
  --manifest manifests/human_impact/crop_canopy/A0_coverage_2003_2022.json

"$CONDA" run --no-capture-output -n vic_global python tools/build_candidate_l_parent_crop_canopy.py \
  "${COMMON[@]}" \
  --output work/human_impact/crop_canopy/CandidateL_v2_parent_crop_canopy_A1_dynamic_2003_2022.nc \
  --manifest manifests/human_impact/crop_canopy/A1_parent_crop_canopy_2003_2022.json
