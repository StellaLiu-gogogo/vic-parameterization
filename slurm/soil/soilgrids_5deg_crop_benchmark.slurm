#!/usr/bin/env bash
#SBATCH --job-name=sg_5deg_crop
#SBATCH --array=0-23%6
#SBATCH --time=00:20:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --output=logs/soil/soilgrids_5deg_crop_%A_%a.out
#SBATCH --error=logs/soil/soilgrids_5deg_crop_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
source_dir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/sahara_10deg_benchmark_v1"
outdir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/sahara_5deg_benchmark_v1"
properties=(sand silt clay bdod)
depths=(0-5cm 5-15cm 15-30cm 30-60cm 60-100cm 100-200cm)
property=${properties[$((SLURM_ARRAY_TASK_ID / 6))]}
depth=${depths[$((SLURM_ARRAY_TASK_ID % 6))]}
stem="${property}_${depth}_mean"
source="${source_dir}/${stem}.tif"
output="${outdir}/${stem}.tif"
temporary="${outdir}/.${stem}.partial.${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}.tif"

cd "${project}"
mkdir -p logs/soil "${outdir}"
test -f "${source}"
test ! -e "${output}"
trap 'rm -f "${temporary}"' EXIT

# Exact 5-10 E, 25-30 N crop from the common 1/480-degree grid; no resampling.
conda run -n vic_global gdal_translate \
  -of GTiff -ot Float32 -projwin 5 30 10 25 \
  -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES \
  "${source}" "${temporary}"
mv "${temporary}" "${output}"
trap - EXIT
sha256sum "${output}"
