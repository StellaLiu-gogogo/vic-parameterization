#!/usr/bin/env bash
#SBATCH --job-name=sg_global_build
#SBATCH --array=0-302%5
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=96G
#SBATCH --output=logs/soil/global_build/soilgrids_global_build_%A_%a.out
#SBATCH --error=logs/soil/global_build/soilgrids_global_build_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest="${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json"
predictor_root="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_candidate_v1/predictors"
product_root="${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_candidate_v1/tiles"
qa_root="${project}/manifests/soil/soilgrids_global_candidate_v1/tile_qa"
inventory_root="${project}/manifests/soil/soilgrids_global_candidate_v1/predictor_inventory"

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/global_build "${product_root}" "${qa_root}" "${inventory_root}"

tile_id=$(conda run -n vic_global python -c '
import json, sys
d=json.load(open(sys.argv[1]))
assert d["status"] == "authorized_candidate_intermediate_production"
print(d["tiles"][int(sys.argv[2])]["tile_id"])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
predictors="${predictor_root}/${tile_id}"
output="${product_root}/${tile_id}.nc"
qa="${qa_root}/${tile_id}.json"
inventory="${inventory_root}/${tile_id}.json"

shopt -s nullglob
files=("${predictors}"/*.tif)
if [[ ${#files[@]} -ne 24 ]]; then
  echo "Expected 24 predictor files, found ${#files[@]} for ${tile_id}" >&2
  exit 2
fi
test ! -e "${output}"
test ! -e "${qa}"
test ! -e "${inventory}"

conda run -n vic_global python -m vic_parameter.soil.cli \
  inventory "${files[@]}" --output "${inventory}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  build-soilgrids-tile "${predictors}" "${output}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-soilgrids-tile "${output}" --output "${qa}"
sha256sum "${output}" "${qa}" "${inventory}"
