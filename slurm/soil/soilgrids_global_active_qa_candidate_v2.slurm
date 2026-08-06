#!/usr/bin/env bash
#SBATCH --job-name=sg_active_qa
#SBATCH --array=0-302%12
#SBATCH --time=00:30:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --output=logs/soil/global_active_qa/soilgrids_active_qa_%A_%a.out
#SBATCH --error=logs/soil/global_active_qa/soilgrids_active_qa_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest="${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json"
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
tile_root="${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_candidate_v1/tiles"
qa_root="${project}/manifests/soil/soilgrids_global_candidate_v1/tile_qa_active_mask_v2"

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/global_active_qa "${qa_root}"

mapfile -t tile < <(conda run -n vic_global python -c '
import json, sys
d=json.load(open(sys.argv[1]))
t=d["tiles"][int(sys.argv[2])]
for key in ("tile_id", "row_start", "row_stop", "column_start", "column_stop"):
    print(t[key])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")

input="${tile_root}/${tile[0]}.nc"
output="${qa_root}/${tile[0]}.json"
test -f "${input}"
test ! -e "${output}"
conda run -n vic_global python -m vic_parameter.soil.cli qa-soilgrids-tile \
  "${input}" --output "${output}" --domain "${domain}" \
  --row-start "${tile[1]}" --row-stop "${tile[2]}" \
  --column-start "${tile[3]}" --column-stop "${tile[4]}"
