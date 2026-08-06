#!/usr/bin/env bash
#SBATCH --job-name=fao_prior
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-302%24
#SBATCH --output=logs/soil/fao_prior/fao_prior_%A_%a.out
#SBATCH --error=logs/soil/fao_prior/fao_prior_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
surfaces=${project}/intermediate/soil/vic_soil_fao_wise_cosby_5m_v1/source_surfaces_v1
output_root=${project}/candidates/soil/vic_soil_fao_wise_cosby_5m_prior_candidate_v1/tiles
qa_root=${project}/manifests/soil/fao_wise_global_prior_candidate_v1/tile_qa

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/fao_prior "${output_root}" "${qa_root}"

readarray -t tile < <(conda run -n vic_global python -c '
import json, sys
d = json.load(open(sys.argv[1]))
x = d["tiles"][int(sys.argv[2])]
print(x["tile_id"])
print(x["row_start"]); print(x["row_stop"])
print(x["column_start"]); print(x["column_stop"])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")

output=${output_root}/${tile[0]}.nc
qa=${qa_root}/${tile[0]}.json
test ! -e "${output}"
test ! -e "${qa}"

conda run -n vic_global python -m vic_parameter.soil.cli build-fao-wise-tile \
  "${surfaces}" "${domain}" "${output}" \
  --row-start "${tile[1]}" --row-stop "${tile[2]}" \
  --column-start "${tile[3]}" --column-stop "${tile[4]}"
conda run -n vic_global python -m vic_parameter.soil.cli qa-fao-wise-tile \
  "${output}" --output "${qa}"
sha256sum "${output}" "${qa}"
