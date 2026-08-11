#!/usr/bin/env bash
#SBATCH --job-name=soil_fig_v10v2
#SBATCH --partition=main
#SBATCH --time=04:00:00
#SBATCH --mem=192G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/soil/figures_v10_v2/%x_%j.out
#SBATCH --error=logs/soil/figures_v10_v2/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
candidate=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc
reference=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output=${project}/figures/soil/soilgrids2_cosby_residual_candidate_v10_acceptance_v2
checksums=${output}/acceptance_package.sha256

cd "${project}"
mkdir -p logs/soil/figures_v10_v2 "${output}"
test -s "${candidate}"
test -s "${reference}"
test -s "${domain}"
test ! -e "${output}/acceptance_statistics.json"
test ! -e "${checksums}"

export MPLBACKEND=Agg
export OMP_NUM_THREADS=1
conda run -n vic_global python \
  tools/plot_soilgrids2_cosby_residual_v10_acceptance.py \
  "${candidate}" "${reference}" "${domain}" "${output}"

test "$(find "${output}" -maxdepth 1 -name '*.png' -type f | wc -l)" -eq 38
test -s "${output}/acceptance_statistics.json"
find "${output}" -maxdepth 1 -type f \( -name '*.png' -o -name 'acceptance_statistics.json' \) -print0 \
  | sort -z | xargs -0 sha256sum > "${checksums}"
test -s "${checksums}"
