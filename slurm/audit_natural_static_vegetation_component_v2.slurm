#!/bin/bash
#SBATCH --job-name=qa-nats-veg
#SBATCH --partition=main
#SBATCH --time=04:00:00
#SBATCH --mem=160G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/natural_bundle/static_veg_qa_%j.out
#SBATCH --error=logs/natural_bundle/static_veg_qa_%j.err
set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${PROJECT}"; mkdir -p logs/natural_bundle figures/natural/static_vegetation_component_v2 manifests/verification/natural_bundle
source "$(conda info --base)/etc/profile.d/conda.sh"; conda activate vic_global; set -u
python tools/audit_natural_static_vegetation_component.py \
 --component outputs/natural/components/natural_static_vegetation_barren_fallback_soil-v10-grid_v2.nc \
 --soil candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc \
 --cv-fallback-source outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc \
 --output-dir figures/natural/static_vegetation_component_v2 \
 --manifest manifests/verification/natural_bundle/natural_static_vegetation_component_soil-v10-grid_v2.json
