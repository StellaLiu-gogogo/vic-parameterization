#!/bin/bash
#SBATCH --job-name=qa-root-a-b
#SBATCH --partition=main
#SBATCH --time=08:00:00
#SBATCH --mem=192G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/root_b/root_ab_qa_%j.out
#SBATCH --error=logs/root_b/root_ab_qa_%j.err

set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${PROJECT}"
mkdir -p logs/root_b figures/natural/root_a_b_v1 manifests/verification/root
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

python tools/qa_compare_root_a_b.py \
  --root-a outputs/natural/root/root_vic14_legacy5min_v1.nc \
  --root-b outputs/natural/root/root_zeng2001_igbp_soil_v10_v1.nc \
  --soil candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc \
  --vegetation outputs/natural/components/natural_static_vegetation_barren_fallback_v1.nc \
  --output-dir figures/natural/root_a_b_v1 \
  --manifest manifests/verification/root/root_a_b_soil_v10_comparison_v1.json
