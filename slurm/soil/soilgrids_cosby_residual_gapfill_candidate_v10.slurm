#!/usr/bin/env bash
#SBATCH --job-name=cos_res_gap10
#SBATCH --partition=main
#SBATCH --time=00:45:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-302%48
#SBATCH --output=logs/soil/cosby_residual_gapfill_v10/%A_%a.out
#SBATCH --error=logs/soil/cosby_residual_gapfill_v10/%A_%a.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
soilgrids_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_candidate_v10/tiles
fao_root=${project}/candidates/soil/vic_soil_fao_wise_cosby_5m_prior_candidate_v1/tiles
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_gapfill_5m_candidate_v10/tiles
qa_root=${project}/manifests/soil/soilgrids_cosby_residual_gapfill_candidate_v10/tile_qa

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/cosby_residual_gapfill_v10 "${output_root}" "${qa_root}"
tile_id=$(conda run -n vic_global python -c 'import json,sys; print(json.load(open(sys.argv[1]))["tiles"][int(sys.argv[2])]["tile_id"])' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
soilgrids=${soilgrids_root}/${tile_id}.nc
fao=${fao_root}/${tile_id}.nc
output=${output_root}/${tile_id}.nc
qa=${qa_root}/${tile_id}.json
test ! -e "${output}"
test ! -e "${qa}"

mapfile -t neighbor_paths < <(conda run -n vic_global python -c '
import json,pathlib,sys
d=json.load(open(sys.argv[1])); i=int(sys.argv[2]); root=pathlib.Path(sys.argv[3]); t=d["tiles"][i]
r=t["row_start"]//d["cells_per_tile_dimension"]; c=t["column_start"]//d["cells_per_tile_dimension"]
n=d["domain_shape"]["lon"]//d["cells_per_tile_dimension"]
for x in d["tiles"]:
 rr=x["row_start"]//d["cells_per_tile_dimension"]; cc=x["column_start"]//d["cells_per_tile_dimension"]
 if abs(rr-r)<=1 and min((cc-c)%n,(c-cc)%n)<=1 and x["tile_id"]!=t["tile_id"]:
  p=root/(x["tile_id"]+".nc")
  if p.is_file(): print(p)
' "${manifest}" "${SLURM_ARRAY_TASK_ID}" "${fao_root}")
neighbor_args=()
for path in "${neighbor_paths[@]}"; do
  [[ -n "${path}" ]] || continue
  neighbor_args+=(--fao-wise-neighbor "${path}")
done

conda run -n vic_global python -m vic_parameter.soil.cli \
  build-soilgrids-gapfill-pilot "${soilgrids}" "${fao}" "${output}" \
  --maximum-nearest-distance-degrees 0.25 "${neighbor_args[@]}"
conda run -n vic_global python -m vic_parameter.soil.cli \
  qa-soilgrids-gapfill-pilot "${output}" --output "${qa}"
sha256sum "${output}" "${qa}"
