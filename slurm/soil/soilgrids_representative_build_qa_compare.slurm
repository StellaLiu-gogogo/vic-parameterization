#!/usr/bin/env bash
#SBATCH --job-name=sg_rep_qa
#SBATCH --array=0-4
#SBATCH --time=00:15:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --output=logs/soil/soilgrids_representative_qa_%A_%a.out
#SBATCH --error=logs/soil/soilgrids_representative_qa_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
tile_config="${project}/configs/soil/soilgrids_representative_1deg_tiles.tsv"
mapfile -t tiles < <(grep -v '^#' "${tile_config}")
read -r tile_id _ <<< "${tiles[${SLURM_ARRAY_TASK_ID}]}"

predictors="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/${tile_id}_1deg_predictors_v1"
soilgrids_tile="${project}/diagnostics/soil/vic_soil_soilgrids2_cosby_5m_v1/${tile_id}_1deg_cosby_5min_intermediate_v1.nc"
qa_report="${project}/manifests/soil/soilgrids_${tile_id}_cosby_5min_intermediate_v1.json"
predictor_manifest="${project}/manifests/soil/soilgrids_${tile_id}_predictors_v1.json"
comparison="${project}/manifests/soil/soil_route_comparison_${tile_id}_1deg_v1.json"
fao_tile="${project}/diagnostics/soil/vic_soil_fao_wise_cosby_5m_v1/tiles/${tile_id}_prior_v1.nc"

cd "${project}"
export PYTHONPATH=src
shopt -s nullglob
predictor_files=("${predictors}"/*.tif)
if [[ ${#predictor_files[@]} -ne 24 ]]; then
  echo "Expected 24 predictor files, found ${#predictor_files[@]} in ${predictors}" >&2
  exit 2
fi

conda run -n vic_global python -m vic_parameter.soil.cli \
  inventory "${predictor_files[@]}" --output "${predictor_manifest}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  build-soilgrids-tile "${predictors}" "${soilgrids_tile}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-soilgrids-tile "${soilgrids_tile}" --output "${qa_report}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  compare-soil-routes "${fao_tile}" "${soilgrids_tile}" --output "${comparison}"

sha256sum "${soilgrids_tile}" "${qa_report}" "${predictor_manifest}" "${comparison}"
