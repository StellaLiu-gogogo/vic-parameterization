#!/usr/bin/env bash
#SBATCH --job-name=sg_gapfill
#SBATCH --partition=main
#SBATCH --time=00:45:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-302%24
#SBATCH --output=logs/soil/global_gapfill/soilgrids_gapfill_%A_%a.out
#SBATCH --error=logs/soil/global_gapfill/soilgrids_gapfill_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
soilgrids_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_candidate_v1/tiles
fao_root=${project}/candidates/soil/vic_soil_fao_wise_cosby_5m_prior_candidate_v1/tiles
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_gapfill_candidate_v1/tiles
qa_root=${project}/manifests/soil/soilgrids_global_gapfill_candidate_v1/tile_qa

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/global_gapfill "${output_root}" "${qa_root}"

tile_id=$(conda run -n vic_global python -c '
import json, sys
d = json.load(open(sys.argv[1]))
print(d["tiles"][int(sys.argv[2])]["tile_id"])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
soilgrids=${soilgrids_root}/${tile_id}.nc
fao=${fao_root}/${tile_id}.nc
output=${output_root}/${tile_id}.nc
qa=${qa_root}/${tile_id}.json

test -f "${soilgrids}"
test -f "${fao}"
test ! -e "${output}"
test ! -e "${qa}"

conda run -n vic_global python -m vic_parameter.soil.cli \
  build-soilgrids-gapfill-pilot "${soilgrids}" "${fao}" "${output}" \
  --maximum-nearest-distance-degrees 0.25
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-soilgrids-gapfill-pilot "${output}" --output "${qa}"
sha256sum "${output}" "${qa}"
