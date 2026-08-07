#!/bin/bash -l
#SBATCH --job-name=modis_crop
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/logs/modis_crop_%A_%a.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/logs/modis_crop_%A_%a.err
# v1 2003 pilot is retained; v2 rebuilds the complete series with final QA metadata.
#SBATCH --array=0-19
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=32G
#SBATCH --qos=std

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
domain=/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/domain/global/vic_global_5min_domain_nogl.nc
year=$((2003 + SLURM_ARRAY_TASK_ID))
source="${project}/work/modis_regrid/annual_v2/MCD12Q1_LC_Type2_${year}_os40_v2.nc"
output="${project}/work/human_impact/modis/cropland/MODIS_LC_Type2_cropland_scenarios_${year}_5min_domain_nogl_v2.nc"
summary="${project}/manifests/human_impact/modis_cropland_${year}_summary_v2.json"

module purge
module load 2024
mkdir -p "${project}/logs" "$(dirname "$output")" "$(dirname "$summary")"
cd "$project"
export PYTHONPATH="${project}/src${PYTHONPATH:+:${PYTHONPATH}}"
conda run --no-capture-output -n vic_global python tools/build_modis_cropland_year.py \
    --source "$source" --domain "$domain" --output "$output" --summary "$summary"
