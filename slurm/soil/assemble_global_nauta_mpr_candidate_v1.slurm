#!/usr/bin/env bash
#SBATCH --job-name=nauta_mpr_assemble_v1
#SBATCH --partition=main
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/soil/nauta_mpr_global_v1/%x_%j.out
#SBATCH --error=logs/soil/nauta_mpr_global_v1/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
tiles=${project}/candidates/soil/nauta_mpr_reproduced_5m_candidate_v1/tiles
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
template=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output_root=${project}/candidates/soil/nauta_mpr_reproduced_5m_image_driver_candidate_v1
output=${output_root}/vic_global_5min_nauta_mpr_reproduced_image_driver_candidate_v1.nc
report_root=${project}/manifests/soil/nauta_mpr_reproduced_v1
report=${report_root}/global_assembly_v1.json
python=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/nauta_mpr_global_v1 "${output_root}" "${report_root}"
test "$(find "${tiles}" -maxdepth 1 -name '*.nc' -type f | wc -l)" -eq 303
test ! -e "${output}"
test ! -e "${output}.partial"
test ! -e "${output}.sha256"
test ! -e "${report}"
test ! -e "${report}.partial"

"${python}" tools/assemble_global_nauta_mpr_candidate.py \
  "${tiles}" "${manifest}" "${template}" "${domain}" "${output}" \
  --report "${report}"
sha256sum "${output}" > "${output}.sha256"
sha256sum "${report}" > "${report}.sha256"
test -s "${output}"
test -s "${output}.sha256"
test -s "${report}"
test -s "${report}.sha256"
