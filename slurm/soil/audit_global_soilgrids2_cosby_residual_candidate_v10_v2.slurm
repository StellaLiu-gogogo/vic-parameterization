#!/usr/bin/env bash
#SBATCH --job-name=soil_qa_v10v2
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/soil/global_qa_v10_v2/%x_%j.out
#SBATCH --error=logs/soil/global_qa_v10_v2/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
candidate=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc
template=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
report_root=${project}/manifests/soil/soilgrids2_cosby_residual_image_driver_candidate_v10
report=${report_root}/global_qa_v2.json

cd "${project}"
mkdir -p logs/soil/global_qa_v10_v2 "${report_root}"
test -s "${candidate}"
test ! -e "${report}"
test ! -e "${report}.partial"
test ! -e "${report}.sha256"

/home/WUR/liu297/miniconda3/envs/vic_global/bin/python \
  tools/audit_global_soil_image_candidate.py \
  "${candidate}" "${template}" "${domain}" "${report}" \
  --lat-chunk 120 \
  --expected-isolated-bulk-density-gapfill-count 0 \
  --expected-moisture-invalid-default-count 38 \
  --expected-phi-compatibility-count 32572 \
  --expected-wilting-repair-count 6999 \
  --expected-critical-repair-count 0
sha256sum "${report}" > "${report}.sha256"
test -s "${report}"
test -s "${report}.sha256"
