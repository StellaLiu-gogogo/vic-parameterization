#!/usr/bin/env bash
#SBATCH --job-name=soil_assemble_v5
#SBATCH --partition=main
#SBATCH --time=02:00:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=2
#SBATCH --output=logs/soil/global_assembly_v5/%x_%j.out
#SBATCH --error=logs/soil/global_assembly_v5/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
tiles=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_vic_constraints_candidate_v7/tiles
template=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_image_driver_smoke_candidate_v5
output=${output_root}/vic_global_5min_soilgrids2_cosby_image_driver_smoke_candidate_v5.nc

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/global_assembly_v5 "${output_root}"
test ! -e "${output}"
test ! -e "${output}.partial"

conda run -n vic_global python tools/assemble_global_soil_image_candidate.py \
  "${tiles}" "${template}" "${domain}" "${output}"
sha256sum "${output}" > "${output}.sha256"
