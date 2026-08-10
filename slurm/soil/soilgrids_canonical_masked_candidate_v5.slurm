#!/usr/bin/env bash
#SBATCH --job-name=sg_mask_v5
#SBATCH --partition=main
#SBATCH --time=00:30:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-302%48
#SBATCH --output=logs/soil/canonical_mask_v5/soil_mask_%A_%a.out
#SBATCH --error=logs/soil/canonical_mask_v5/soil_mask_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
input_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_depth_baseflow_candidate_v4_final_fallback/tiles
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_canonical_masked_candidate_v5/tiles
qa_root=${project}/manifests/soil/soilgrids_canonical_masked_candidate_v5/tile_qa

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/canonical_mask_v5 "${output_root}" "${qa_root}"

tile_id=$(conda run -n vic_global python -c '
import json, sys
d = json.load(open(sys.argv[1]))
print(d["tiles"][int(sys.argv[2])]["tile_id"])
' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
input=${input_root}/${tile_id}.nc
output=${output_root}/${tile_id}.nc
mask_qa=${qa_root}/${tile_id}.canonical_mask.json
depth_qa=${qa_root}/${tile_id}.effective_depth.json

test -f "${input}"
test -f "${domain}"
test ! -e "${output}"
test ! -e "${mask_qa}"
test ! -e "${depth_qa}"

conda run -n vic_global python -m vic_parameter.soil.cli \
  apply-canonical-mask "${input}" "${domain}" "${output}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-canonical-mask "${output}" "${domain}" --output "${mask_qa}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-effective-depth "${output}" --output "${depth_qa}"
sha256sum "${output}" "${mask_qa}" "${depth_qa}"
