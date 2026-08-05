#!/usr/bin/env bash
#SBATCH --job-name=sg_vrt_manifest
#SBATCH --time=00:15:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
#SBATCH --output=logs/soil/soilgrids_vrt_manifest_%j.out
#SBATCH --error=logs/soil/soilgrids_vrt_manifest_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
snapshot="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/master_vrt_snapshot_v1"
manifest="${project}/manifests/soil/soilgrids_master_vrt_snapshot_v1.json"

cd "${project}"
export PYTHONPATH=src
shopt -s nullglob
files=("${snapshot}"/*.vrt)
if [[ ${#files[@]} -ne 48 ]]; then
  echo "Expected 48 remote/local VRT files, found ${#files[@]}" >&2
  exit 2
fi
conda run -n vic_global python -m vic_parameter.soil.cli \
  inventory "${files[@]}" --output "${manifest}"
sha256sum "${manifest}"
