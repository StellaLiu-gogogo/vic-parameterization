#!/usr/bin/env bash
#SBATCH --job-name=sg_10deg_bench
#SBATCH --array=0-23%2
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=6G
#SBATCH --output=logs/soil/soilgrids_10deg_benchmark_%A_%a.out
#SBATCH --error=logs/soil/soilgrids_10deg_benchmark_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
root=https://files.isric.org/soilgrids/latest/data
outdir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/sahara_10deg_benchmark_v1"
properties=(sand silt clay bdod)
depths=(0-5cm 5-15cm 15-30cm 30-60cm 60-100cm 100-200cm)
property=${properties[$((SLURM_ARRAY_TASK_ID / 6))]}
depth=${depths[$((SLURM_ARRAY_TASK_ID % 6))]}
stem="${property}_${depth}_mean"
url="/vsicurl/${root}/${property}/${stem}.vrt"
output="${outdir}/${stem}.tif"
temporary="${outdir}/.${stem}.partial.${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}.tif"

cd "${project}"
mkdir -p logs/soil "${outdir}"
test ! -e "${output}"
trap 'rm -f "${temporary}" "${temporary}.aux.xml"' EXIT

# Retry transient range-read failures observed on the multi-megabyte master VRT.
export GDAL_HTTP_MAX_RETRY=5
export GDAL_HTTP_RETRY_DELAY=10
export CPL_VSIL_CURL_CACHE_SIZE=67108864

# Benchmark extent is 5-15 E, 20-30 N. This measures remote throughput and
# storage only; it is not an accepted global-production tile.
conda run -n vic_global gdalwarp \
  -of GTiff -ot Float32 \
  -te 5 20 15 30 -te_srs EPSG:4326 \
  -t_srs EPSG:4326 -tr 0.0020833333333333333 0.0020833333333333333 -tap \
  -r bilinear -srcnodata -32768 -dstnodata -9999 \
  -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES \
  -co BIGTIFF=IF_SAFER \
  "${url}" "${temporary}"

mv "${temporary}" "${output}"
trap - EXIT
sha256sum "${output}"
