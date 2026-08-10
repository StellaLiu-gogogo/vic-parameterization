#!/usr/bin/env bash
#SBATCH --job-name=soil_vic_v7
#SBATCH --partition=main
#SBATCH --time=00:30:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-302%48
#SBATCH --output=logs/soil/vic_constraints_v7/%A_%a.out
#SBATCH --error=logs/soil/vic_constraints_v7/%A_%a.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
input_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_bulk_density_complete_candidate_v6/tiles
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_vic_constraints_candidate_v7/tiles
defaults=${project}/manifests/soil/soil_island_coastal_defaults_v1.json

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/vic_constraints_v7 "${output_root}"
tile_id=$(conda run -n vic_global python -c 'import json,sys; print(json.load(open(sys.argv[1]))["tiles"][int(sys.argv[2])]["tile_id"])' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
input=${input_root}/${tile_id}.nc
output=${output_root}/${tile_id}.nc
test ! -e "${output}"
conda run -n vic_global python tools/apply_soil_vic_constraints_v7.py "${input}" "${defaults}" "${output}"
sha256sum "${output}"
