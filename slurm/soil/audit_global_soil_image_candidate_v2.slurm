#!/usr/bin/env bash
#SBATCH --job-name=soil_global_qa_v4
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/soil/global_qa_v4/%x_%j.out
#SBATCH --error=logs/soil/global_qa_v4/%x_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
candidate=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_image_driver_smoke_candidate_v4/vic_global_5min_soilgrids2_cosby_image_driver_smoke_candidate_v4.nc
template=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
report=${project}/manifests/soil/soilgrids_image_driver_smoke_candidate_v4/global_qa.json

cd "${project}"
mkdir -p logs/soil/global_qa_v4 "$(dirname "${report}")"
test ! -e "${report}"
/home/WUR/liu297/miniconda3/envs/vic_global/bin/python tools/audit_global_soil_image_candidate.py \
  "${candidate}" "${template}" "${domain}" "${report}"
sha256sum "${report}" > "${report}.sha256"
