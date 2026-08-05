#!/usr/bin/env bash
#SBATCH --job-name=sg_vrt_smoke
#SBATCH --time=00:30:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --output=logs/soil/soilgrids_vrt_smoke_%j.out
#SBATCH --error=logs/soil/soilgrids_vrt_smoke_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
url=/vsicurl/https://files.isric.org/soilgrids/latest/data/sand/sand_0-5cm_mean.vrt
outdir="${project}/diagnostics/soil/vic_soil_soilgrids2_cosby_5m_v1/access_smoke"
output="${outdir}/amazon_1deg_sand_0-5cm_mean_access_only.tif"

cd "${project}"
mkdir -p logs/soil "${outdir}"
test ! -e "${output}"
temporary="${outdir}/.amazon_1deg_sand_0-5cm_mean_access_only.partial.${SLURM_JOB_ID}.tif"
trap 'rm -f "${temporary}" "${temporary}.aux.xml"' EXIT

# Nearest-neighbour is used only to verify remote access and projection. This
# raster is not an accepted scientific intermediate and must not feed a PTF.
conda run -n vic_global gdalwarp \
  -of GTiff \
  -te -68 -4 -67 -3 -te_srs EPSG:4326 \
  -t_srs EPSG:4326 -tr 0.0020833333333333333 0.0020833333333333333 -tap \
  -r near -dstnodata -9999 \
  -co COMPRESS=DEFLATE -co TILED=YES \
  "${url}" "${temporary}"
conda run -n vic_global gdalinfo -json -stats "${temporary}"
mv "${temporary}" "${output}"
rm -f "${temporary}.aux.xml"
trap - EXIT
sha256sum "${output}"
