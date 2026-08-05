#!/usr/bin/env bash
#SBATCH --job-name=sg_10deg_build
#SBATCH --time=01:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=64G
#SBATCH --output=logs/soil/soilgrids_10deg_build_%j.out
#SBATCH --error=logs/soil/soilgrids_10deg_build_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
predictors="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/sahara_10deg_benchmark_v1"
output="${project}/diagnostics/soil/vic_soil_soilgrids2_cosby_5m_v1/sahara_10deg_cosby_5min_benchmark_v1.nc"
qa="${project}/manifests/soil/soilgrids_sahara_10deg_cosby_5min_benchmark_v1.json"
inventory="${project}/manifests/soil/soilgrids_sahara_10deg_predictors_benchmark_v1.json"

cd "${project}"
export PYTHONPATH=src
shopt -s nullglob
files=("${predictors}"/*.tif)
if [[ ${#files[@]} -ne 24 ]]; then
  echo "Expected 24 predictor files, found ${#files[@]}" >&2
  exit 2
fi

if [[ ! -e "${inventory}" ]]; then
  conda run -n vic_global python -m vic_parameter.soil.cli \
    inventory "${files[@]}" --output "${inventory}"
fi
conda run -n vic_global python -m vic_parameter.soil.cli \
  build-soilgrids-tile "${predictors}" "${output}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-soilgrids-tile "${output}" --output "${qa}"
sha256sum "${output}" "${qa}" "${inventory}"
