#!/usr/bin/env bash
#SBATCH --job-name=nauta_mpr_patch_v2
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/soil/nauta_mpr_global_v1/%x_%j.out
#SBATCH --error=logs/soil/nauta_mpr_global_v1/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
source_candidate=${project}/candidates/soil/nauta_mpr_reproduced_5m_image_driver_candidate_v1/vic_global_5min_nauta_mpr_reproduced_image_driver_candidate_v1.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output_root=${project}/candidates/soil/nauta_mpr_reproduced_5m_image_driver_candidate_v2
output=${output_root}/vic_global_5min_nauta_mpr_reproduced_image_driver_candidate_v2.nc
report_root=${project}/manifests/soil/nauta_mpr_reproduced_v1
report=${report_root}/vic_depth_roundoff_patch_v2.json
python=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/nauta_mpr_global_v1 "${output_root}" "${report_root}"
test -s "${source_candidate}"
test -s "${source_candidate}.sha256"
sha256sum -c "${source_candidate}.sha256"
test ! -e "${output}"
test ! -e "${output}.partial"
test ! -e "${output}.sha256"
test ! -e "${report}"
test ! -e "${report}.partial"
test ! -e "${report}.sha256"

"${python}" tools/patch_nauta_mpr_vic_depth_roundoff.py \
  "${source_candidate}" "${domain}" "${output}" \
  --report "${report}" --expected-count 2038 --lat-chunk 120
sha256sum "${output}" > "${output}.sha256"
sha256sum "${report}" > "${report}.sha256"
test -s "${output}"
test -s "${output}.sha256"
test -s "${report}"
test -s "${report}.sha256"
