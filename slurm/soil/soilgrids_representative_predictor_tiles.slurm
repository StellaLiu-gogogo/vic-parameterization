#!/usr/bin/env bash
#SBATCH --job-name=sg_rep_pred
#SBATCH --array=0-119%6
#SBATCH --time=00:30:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --output=logs/soil/soilgrids_representative_predictor_%A_%a.out
#SBATCH --error=logs/soil/soilgrids_representative_predictor_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
root=https://files.isric.org/soilgrids/latest/data
tile_config="${project}/configs/soil/soilgrids_representative_1deg_tiles.tsv"
properties=(sand silt clay bdod)
depths=(0-5cm 5-15cm 15-30cm 30-60cm 60-100cm 100-200cm)

tile_index=$((SLURM_ARRAY_TASK_ID / 24))
layer_index=$((SLURM_ARRAY_TASK_ID % 24))
mapfile -t tiles < <(grep -v '^#' "${tile_config}")
read -r tile_id west south east north <<< "${tiles[${tile_index}]}"
property=${properties[$((layer_index / 6))]}
depth=${depths[$((layer_index % 6))]}
stem="${property}_${depth}_mean"
url="/vsicurl/${root}/${property}/${stem}.vrt"
outdir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/${tile_id}_1deg_predictors_v1"
output="${outdir}/${stem}.tif"
temporary="${outdir}/.${stem}.partial.${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}.tif"

cd "${project}"
mkdir -p logs/soil "${outdir}"
test ! -e "${output}"
trap 'rm -f "${temporary}" "${temporary}.aux.xml"' EXIT

# Continuous predictors share a common 1/480-degree grid. The nonlinear PTF
# is evaluated on this grid before aggregation to 5 arc-minutes.
conda run -n vic_global gdalwarp \
  -of GTiff -ot Float32 \
  -te "${west}" "${south}" "${east}" "${north}" -te_srs EPSG:4326 \
  -t_srs EPSG:4326 -tr 0.0020833333333333333 0.0020833333333333333 -tap \
  -r bilinear -srcnodata -32768 -dstnodata -9999 \
  -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES \
  "${url}" "${temporary}"

conda run -n vic_global gdalinfo -json -stats "${temporary}"
mv "${temporary}" "${output}"
rm -f "${temporary}.aux.xml"
trap - EXIT
sha256sum "${output}"
