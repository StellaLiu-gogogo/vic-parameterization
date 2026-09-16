#!/usr/bin/env bash
#SBATCH --job-name=nauta_mpr_audit_v3
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/soil/nauta_mpr_global_v1/%x_%j.out
#SBATCH --error=logs/soil/nauta_mpr_global_v1/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
candidate=${project}/candidates/soil/nauta_mpr_reproduced_5m_image_driver_candidate_v2/vic_global_5min_nauta_mpr_reproduced_image_driver_candidate_v2.nc
template=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
report_root=${project}/manifests/soil/nauta_mpr_reproduced_v1
report=${report_root}/global_audit_v3.json
python=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/nauta_mpr_global_v1 "${report_root}"
test -s "${candidate}"
test -s "${candidate}.sha256"
sha256sum -c "${candidate}.sha256"
test ! -e "${report}"
test ! -e "${report}.partial"
test ! -e "${report}.sha256"

"${python}" tools/audit_global_nauta_mpr_candidate.py \
  "${candidate}" "${template}" "${domain}" "${report}" \
  --lat-chunk 120 --expected-product-id nauta_mpr_reproduced_5m_candidate_v2
grep -q '"ok": true' "${report}"
sha256sum "${report}" > "${report}.sha256"
test -s "${report}"
test -s "${report}.sha256"
