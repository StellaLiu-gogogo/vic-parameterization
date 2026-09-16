#!/usr/bin/env bash
#SBATCH --job-name=nauta_mpr_v1
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=2
#SBATCH --array=0-302%12
#SBATCH --output=logs/soil/nauta_mpr_v1/%x_%A_%a.out
#SBATCH --error=logs/soil/nauta_mpr_v1/%x_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
config=${project}/configs/soil/nauta_mpr_reproduced_v1.yaml
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output_root=${project}/candidates/soil/nauta_mpr_reproduced_5m_candidate_v1/tiles
qa_root=${project}/manifests/soil/nauta_mpr_reproduced_v1/global_tile_qa
python=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/nauta_mpr_v1 "${output_root}" "${qa_root}"

readarray -t tile < <("${python}" -c '
import json, sys
x = json.load(open(sys.argv[1]))["tiles"][int(sys.argv[2])]
for key in ("tile_id", "west", "east", "south", "north", "active_cell_count"):
    print(x[key])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")

output=${output_root}/${tile[0]}.nc
report=${qa_root}/${tile[0]}.json
build_report=${qa_root}/${tile[0]}_build.json
checksum=${output}.sha256
test ! -e "${output}"
test ! -e "${report}"
test ! -e "${build_report}"
test ! -e "${checksum}"

"${python}" tools/build_nauta_mpr_tile.py \
  --config "${config}" \
  --bounds "${tile[1]}" "${tile[2]}" "${tile[3]}" "${tile[4]}" \
  --domain "${domain}" \
  --output "${output}" \
  --report "${build_report}"
"${python}" tools/qa_nauta_mpr_production_tile.py \
  "${output}" --expected-active-cells "${tile[5]}" --output "${report}"
sha256sum "${output}" > "${checksum}"
