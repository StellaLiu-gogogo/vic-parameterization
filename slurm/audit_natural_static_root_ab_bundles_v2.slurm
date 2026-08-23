#!/bin/bash
#SBATCH --job-name=audit-nats-v2
#SBATCH --partition=main
#SBATCH --time=08:00:00
#SBATCH --mem=160G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/natural_bundle/audit_v2_%j.out
#SBATCH --error=logs/natural_bundle/audit_v2_%j.err

set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${PROJECT}"
mkdir -p logs/natural_bundle figures/natural/bundles_v2 manifests/verification/natural_bundle
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

python tools/audit_natural_static_bundles.py \
  --root-a-bundle outputs/natural/bundles/v2/vic_global_5min_natural_static_soil-v10_root-a_v2.nc \
  --root-b-bundle outputs/natural/bundles/v2/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v2.nc \
  --soil candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc \
  --snow outputs/snowbands/snowbands_hydrosheds_5min_nogl.nc \
  --vegetation outputs/natural/components/natural_static_vegetation_barren_fallback_soil-v10-grid_v2.nc \
  --root-a outputs/natural/root/root_vic14_legacy5min_v1.nc \
  --root-b outputs/natural/root/root_zeng2001_igbp_soil_v10_v1.nc \
  --library outputs/natural/vegetation_library/vegetation_library_vic14_legacy5min_v1.nc \
  --output-dir figures/natural/bundles_v2 \
  --manifest manifests/verification/natural_bundle/natural_static_root_ab_bundles_v2.json
