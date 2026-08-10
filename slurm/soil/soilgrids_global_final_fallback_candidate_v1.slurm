#!/usr/bin/env bash
#SBATCH --job-name=sg_final_fb
#SBATCH --partition=main
#SBATCH --time=00:30:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-302%48
#SBATCH --output=logs/soil/global_final_fallback/soil_final_fallback_%A_%a.out
#SBATCH --error=logs/soil/global_final_fallback/soil_final_fallback_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
input_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_gapfill_candidate_v2_halo/tiles
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_final_fallback_candidate_v1/tiles
qa_root=${project}/manifests/soil/soilgrids_global_final_fallback_candidate_v1/tile_qa
soil_table=/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/0.5deg/global_soil_param_new
compact_header=/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/2deg/world.soil.parameter.hdr
defaults=${project}/manifests/soil/soil_island_coastal_defaults_v1.json

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/global_final_fallback "${output_root}" "${qa_root}"

tile_id=$(conda run -n vic_global python -c '
import json, sys
d = json.load(open(sys.argv[1]))
print(d["tiles"][int(sys.argv[2])]["tile_id"])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
input=${input_root}/${tile_id}.nc
output=${output_root}/${tile_id}.nc
qa=${qa_root}/${tile_id}.json

test -f "${input}"
test -f "${soil_table}"
test -f "${compact_header}"
test -f "${defaults}"
test ! -e "${output}"
test ! -e "${qa}"

conda run -n vic_global python -m vic_parameter.soil.cli \
  apply-final-fallback "${input}" "${soil_table}" "${compact_header}" \
  "${defaults}" "${output}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-soilgrids-gapfill-pilot "${output}" --output "${qa}"
sha256sum "${output}" "${qa}"
