#!/bin/bash
#SBATCH --job-name=nat-static-veg
#SBATCH --partition=main
#SBATCH --time=08:00:00
#SBATCH --mem=160G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/natural_bundle/static_veg_%j.out
#SBATCH --error=logs/natural_bundle/static_veg_%j.err

set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${PROJECT}"
mkdir -p logs/natural_bundle outputs/natural/components
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

python tools/build_natural_static_vegetation_component.py \
  --cv outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc \
  --lai outputs/vegetation/final_vic14/lai_VIC14_static_climatology_2003_2022_domain_nogl.nc \
  --fcanopy outputs/vegetation/final_vic14/fcanopy_VIC14_static_climatology_2003_2022_domain_nogl.nc \
  --albedo outputs/vegetation/final_vic14/albedo_VIC14_static_climatology_2003_2022_domain_nogl.nc \
  --coordinate-template candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc \
  --output outputs/natural/components/natural_static_vegetation_barren_fallback_soil-v10-grid_v2.nc
