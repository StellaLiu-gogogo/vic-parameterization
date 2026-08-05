#!/usr/bin/env bash
#SBATCH --job-name=fao_wise_tiles
#SBATCH --array=0-5
#SBATCH --time=01:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --output=logs/soil/fao_wise_tile_%A_%a.out
#SBATCH --error=logs/soil/fao_wise_tile_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
archive=/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/vicsoil_global.tar.gz
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc

case "${SLURM_ARRAY_TASK_ID}" in
  0) name=amazon_humid; rows="612 672"; columns="1320 1380" ;;
  1) name=sahara_arid; rows="912 972"; columns="2280 2340" ;;
  2) name=himalaya_mountain; rows="996 1056"; columns="3180 3240" ;;
  3) name=siberia_high_latitude; rows="1452 1512"; columns="3360 3420" ;;
  4) name=indonesia_coast_island; rows="636 696"; columns="3576 3636" ;;
  5) name=dateline_east; rows="1272 1332"; columns="4296 4320" ;;
  *) echo "Unexpected array index" >&2; exit 2 ;;
esac
read -r row_start row_stop <<< "${rows}"
read -r column_start column_stop <<< "${columns}"

outdir="${project}/diagnostics/soil/vic_soil_fao_wise_cosby_5m_v1/tiles"
reportdir="${project}/manifests/soil/fao_wise_tiles"
output="${outdir}/${name}_prior_v1.nc"
report="${reportdir}/${name}_prior_v1.json"

cd "${project}"
mkdir -p logs/soil "${outdir}" "${reportdir}"
test ! -e "${output}"
test ! -e "${report}"
export PYTHONPATH="${project}/src:${project}"

conda run -n vic_global python -m vic_parameter.soil.cli build-fao-wise-tile \
  "${archive}" "${domain}" "${output}" \
  --row-start "${row_start}" --row-stop "${row_stop}" \
  --column-start "${column_start}" --column-stop "${column_stop}"

conda run -n vic_global python -m vic_parameter.soil.cli qa-fao-wise-tile \
  "${output}" --output "${report}"
