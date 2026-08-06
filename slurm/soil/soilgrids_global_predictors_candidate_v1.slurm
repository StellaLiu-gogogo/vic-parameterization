#!/usr/bin/env bash
#SBATCH --job-name=sg_global_pred
#SBATCH --array=0-7271%12
#SBATCH --time=03:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=6G
#SBATCH --output=logs/soil/global_predictors/soilgrids_global_predictor_%A_%a.out
#SBATCH --error=logs/soil/global_predictors/soilgrids_global_predictor_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
manifest="${project}/manifests/soil/soilgrids_global_10deg_active_tiles_candidate_v1.json"
vrt_dir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/master_vrt_snapshot_v1"
root="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_candidate_v1/predictors"
properties=(sand silt clay bdod)
depths=(0-5cm 5-15cm 15-30cm 30-60cm 60-100cm 100-200cm)

cd "${project}"
mkdir -p logs/soil/global_predictors "${root}"

tile_index=$((SLURM_ARRAY_TASK_ID / 24))
predictor_index=$((SLURM_ARRAY_TASK_ID % 24))
property=${properties[$((predictor_index / 6))]}
depth=${depths[$((predictor_index % 6))]}
stem="${property}_${depth}_mean"

mapfile -t tile < <(conda run -n vic_global python -c '
import json, sys
d=json.load(open(sys.argv[1]))
assert d["status"] == "authorized_candidate_intermediate_production"
t=d["tiles"][int(sys.argv[2])]
print(t["tile_id"])
print(t["west"])
print(t["south"])
print(t["east"])
print(t["north"])
' "${manifest}" "${tile_index}")
tile_id=${tile[0]}
outdir="${root}/${tile_id}"
output="${outdir}/${stem}.tif"
temporary="${outdir}/.${stem}.partial.${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}.tif"
source="${vrt_dir}/${stem}.local_remote_tiles.vrt"

mkdir -p "${outdir}"
test -f "${source}"
test ! -e "${output}"
trap 'rm -f "${temporary}" "${temporary}.aux.xml"' EXIT

export GDAL_HTTP_MAX_RETRY=8
export GDAL_HTTP_RETRY_DELAY=15
export CPL_VSIL_CURL_CACHE_SIZE=134217728
for attempt in 1 2 3 4; do
  rm -f "${temporary}" "${temporary}.aux.xml"
  if conda run -n vic_global gdalwarp \
    -of GTiff -ot Float32 \
    -te "${tile[1]}" "${tile[2]}" "${tile[3]}" "${tile[4]}" -te_srs EPSG:4326 \
    -t_srs EPSG:4326 -tr 0.0020833333333333333 0.0020833333333333333 -tap \
    -r bilinear -srcnodata -32768 -dstnodata -9999 \
    -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES -co BIGTIFF=IF_SAFER \
    "${source}" "${temporary}"; then
    break
  fi
  if [[ ${attempt} -eq 4 ]]; then
    echo "gdalwarp failed after ${attempt} complete attempts" >&2
    exit 1
  fi
  sleep $((attempt * 30))
done
mv "${temporary}" "${output}"
trap - EXIT
sha256sum "${output}"
