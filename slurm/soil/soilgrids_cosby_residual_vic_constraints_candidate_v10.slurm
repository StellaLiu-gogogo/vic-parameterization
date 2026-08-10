#!/usr/bin/env bash
#SBATCH --job-name=soil_viccon_v10
#SBATCH --partition=main
#SBATCH --time=00:30:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-302%48
#SBATCH --output=logs/soil/cosby_residual_vic_constraints_v10/%A_%a.out
#SBATCH --error=logs/soil/cosby_residual_vic_constraints_v10/%A_%a.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest=${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json
defaults=${project}/manifests/soil/soil_island_coastal_defaults_v3_cosby_residual.json
input_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_canonical_masked_5m_candidate_v10/tiles
output_root=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_vic_constraints_5m_candidate_v10/tiles

cd "${project}"
export PYTHONPATH=src
mkdir -p logs/soil/cosby_residual_vic_constraints_v10 "${output_root}"
tile_id=$(conda run -n vic_global python -c 'import json,sys; print(json.load(open(sys.argv[1]))["tiles"][int(sys.argv[2])]["tile_id"])' "${manifest}" "${SLURM_ARRAY_TASK_ID}")
input=${input_root}/${tile_id}.nc
output=${output_root}/${tile_id}.nc
checksum=${output}.sha256

test -s "${input}"
test ! -e "${output}"
test ! -e "${checksum}"
conda run -n vic_global python tools/apply_soil_vic_constraints_v7.py \
  "${input}" "${defaults}" "${output}"
conda run -n vic_global python -c 'import sys,xarray as xr,numpy as np; d=xr.open_dataset(sys.argv[1],decode_cf=False); a=np.broadcast_to(np.asarray(d.active_mask,dtype=bool),d.Wpwp_FRACT.shape); p=np.asarray(d.porosity); r=np.asarray(d.resid_moist); wp=np.asarray(d.Wpwp_FRACT); wc=np.asarray(d.Wcr_FRACT); wf=np.asarray(d.Wfc_FRACT); assert np.all(r[a] < (wp*p)[a]); assert np.all(wp[a] < wc[a]); assert np.all(wc[a] <= wf[a]); d.close()' "${output}"
sha256sum "${output}" > "${checksum}"

test -s "${output}"
test -s "${checksum}"
