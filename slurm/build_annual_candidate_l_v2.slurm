#!/bin/bash -l
#SBATCH --job-name=crop_L_v2
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/logs/crop_L_v2_%A_%a.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/logs/crop_L_v2_%A_%a.err
#SBATCH --array=0-19
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --qos=std

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
year=$((2003 + SLURM_ARRAY_TASK_ID))
output="${project}/work/human_impact/cropland_reconciliation/annual_candidate_L_v2/MODIS_MIRCA_v2_candidate_L_${year}_VIC14_domain_nogl.nc"
summary="${project}/manifests/human_impact/cropland_reconciliation_v2/annual_candidate_L_v2_${year}.json"
module purge
module load 2024
mkdir -p "${project}/logs" "$(dirname "$output")" "$(dirname "$summary")"
cd "$project"
export PYTHONPATH="${project}/src${PYTHONPATH:+:${PYTHONPATH}}"
conda run --no-capture-output -n vic_global python tools/build_annual_candidate_l.py \
    --year "$year" \
    --annual-root "${project}/work/modis_regrid/annual_v2" \
    --ratio-root "${project}/work/human_impact/mirca/management_ratios_v2" \
    --snapshot-years 2000 2005 2010 2015 2020 \
    --domain /lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/domain/global/vic_global_5min_domain_nogl.nc \
    --output "$output" --summary "$summary"
