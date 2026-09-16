#!/usr/bin/env bash
#SBATCH --job-name=root_reg_depth_v1
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/soil/root_regolith_depth_v1/%x_%j.out
#SBATCH --error=logs/soil/root_regolith_depth_v1/%x_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
source_candidate=${project}/candidates/soil/nauta_mpr_reproduced_5m_image_driver_candidate_v2/vic_global_5min_nauta_mpr_reproduced_image_driver_candidate_v2.nc
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
pelletier=/lustre/backup/WUR/ESG/dropp001/Data/Primary/Pelletier2016/average_soil_and_sedimentary-deposit_thickness.tif
root_storage=${project}/inputs/soil/root_zone_storage_stocker_v1/cwdx80_forcing.nc
root_depth=${project}/inputs/soil/root_zone_storage_stocker_v1/zroot_cwdx80_forcing.nc
wtd=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/10Analysis/01paper/isimip_gw_paper_script/mean_ensemble_WTD.tif
output_root=${project}/candidates/soil/nauta_mpr_root_regolith_depth_sensitivity_5m_v1
candidate=${output_root}/vic_global_5min_nauta_mpr_root_regolith_depth_sensitivity_v1.nc
diagnostic_root=${project}/diagnostics/soil/root_regolith_depth_sensitivity_5m_v1
diagnostic=${diagnostic_root}/global_depth_diagnostic_v1.nc
report_root=${project}/manifests/soil/root_regolith_depth_sensitivity_5m_v1
report=${report_root}/build_report_v1.json
python=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/root_regolith_depth_v1 "${output_root}" "${diagnostic_root}" "${report_root}"
for path in "${source_candidate}" "${domain}" "${pelletier}" "${root_storage}" "${root_depth}" "${wtd}"; do test -s "${path}"; done
for path in "${candidate}" "${candidate}.partial" "${candidate}.sha256" "${diagnostic}" "${diagnostic}.partial" "${diagnostic}.sha256" "${report}" "${report}.partial" "${report}.sha256"; do test ! -e "${path}"; done

"${python}" tools/build_root_regolith_depth_experiment.py \
  "${source_candidate}" "${domain}" "${pelletier}" "${root_storage}" \
  "${root_depth}" "${wtd}" "${candidate}" "${diagnostic}" "${report}"
sha256sum "${candidate}" > "${candidate}.sha256"
sha256sum "${diagnostic}" > "${diagnostic}.sha256"
sha256sum "${report}" > "${report}.sha256"
