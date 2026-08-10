#!/usr/bin/env bash
#SBATCH --job-name=soil_global_v10
#SBATCH --partition=main
#SBATCH --time=02:00:00
#SBATCH --mem=128G
#SBATCH --cpus-per-task=2
#SBATCH --output=logs/soil/global_assembly_v10/%x_%j.out
#SBATCH --error=logs/soil/global_assembly_v10/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
tiles=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_vic_constraints_5m_candidate_v10/tiles
template=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10
output=${output_root}/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/global_assembly_v10 "${output_root}"
test "$(find "${tiles}" -maxdepth 1 -name '*.nc' -type f | wc -l)" -eq 303
test ! -e "${output}"
test ! -e "${output}.partial"
test ! -e "${output}.sha256"

conda run -n vic_global python tools/assemble_global_soil_image_candidate.py \
  "${tiles}" "${template}" "${domain}" "${output}"
sha256sum "${output}" > "${output}.sha256"
test -s "${output}"
test -s "${output}.sha256"
