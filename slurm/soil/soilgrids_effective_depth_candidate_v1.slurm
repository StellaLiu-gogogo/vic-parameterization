#!/usr/bin/env bash
#SBATCH --job-name=sg_depth
#SBATCH --partition=main
#SBATCH --time=00:30:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=2
#SBATCH --array=0-302%24
#SBATCH --output=logs/soil/effective_depth/soilgrids_effective_depth_%A_%a.out
#SBATCH --error=logs/soil/effective_depth/soilgrids_effective_depth_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
input_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_candidate_v1/tiles
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_effective_depth_candidate_v2/tiles
qa_root=${project}/manifests/soil/soilgrids_effective_depth_candidate_v2/tile_qa
source_root=/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001

mkdir -p "${project}/logs/soil/effective_depth" "${output_root}" "${qa_root}"
tile_id=$(conda run -n vic_global python -c '
import json, sys
d = json.load(open(sys.argv[1]))
assert d["status"] == "authorized_candidate_intermediate_production"
print(d["tiles"][int(sys.argv[2])]["tile_id"])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
input=${input_root}/${tile_id}.nc
output=${output_root}/${tile_id}.nc
qa=${qa_root}/${tile_id}.json

test -f "${input}"
test ! -e "${output}"
test ! -e "${qa}"

cd "${project}"
export PYTHONPATH=${project}/src
conda run -n vic_global python -m vic_parameter.soil.cli build-effective-depth \
  "${input}" \
  "${source_root}/0.5deg/global_soil_param_new" \
  "${source_root}/2deg/world.soil.parameter.hdr" \
  "${output}" \
  --maximum-nearest-distance-km 150 \
  --prior-layer-1-m 0.3 \
  --prior-layer-2-m 0.7
conda run -n vic_global python -m vic_parameter.soil.cli qa-effective-depth \
  "${output}" --output "${qa}"
sha256sum "${output}" "${qa}"
