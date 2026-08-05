#!/usr/bin/env bash
#SBATCH --job-name=sg_local_vrt
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=6G
#SBATCH --output=logs/soil/soilgrids_10deg_local_vrt_%j.out
#SBATCH --error=logs/soil/soilgrids_10deg_local_vrt_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
source_vrt="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/master_vrt_snapshot_smoke_v1/sand_5-15cm_mean.local_remote_tiles.vrt"
outdir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/sahara_10deg_benchmark_v1"
output="${outdir}/sand_5-15cm_mean.tif"
temporary="${outdir}/.sand_5-15cm_mean.local_vrt.partial.${SLURM_JOB_ID}.tif"

cd "${project}"
test -f "${source_vrt}"
test ! -e "${output}"
trap 'rm -f "${temporary}"' EXIT
export GDAL_HTTP_MAX_RETRY=5
export GDAL_HTTP_RETRY_DELAY=10
export CPL_VSIL_CURL_CACHE_SIZE=67108864

conda run -n vic_global gdalwarp \
  -of GTiff -ot Float32 \
  -te 5 20 15 30 -te_srs EPSG:4326 \
  -t_srs EPSG:4326 -tr 0.0020833333333333333 0.0020833333333333333 -tap \
  -r bilinear -srcnodata -32768 -dstnodata -9999 \
  -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES -co BIGTIFF=IF_SAFER \
  "${source_vrt}" "${temporary}"

mv "${temporary}" "${output}"
trap - EXIT
sha256sum "${source_vrt}" "${output}"
