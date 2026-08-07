#!/bin/bash -l
#SBATCH --job-name=mirca_manage
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/logs/mirca_management_%A_%a.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/logs/mirca_management_%A_%a.err
#SBATCH --array=0-3
#SBATCH --time=08:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=96G
#SBATCH --qos=std

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
mirca=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/08HumanImpact/02ForcingLandCover/MIRCAos_backup
years=(2000 2005 2010 2015)
year="${years[$SLURM_ARRAY_TASK_ID]}"
output="${project}/work/human_impact/mirca/management/MIRCA-OS_management_diagnostics_${year}_5min_domain_nogl.nc"

module purge
module load 2024
mkdir -p "${project}/logs" "$(dirname "$output")"
cd "$project"
export PYTHONPATH="${project}/src${PYTHONPATH:+:${PYTHONPATH}}"
conda run -n vic_global python tools/build_mirca_management_year.py \
    --mirca-root "$mirca" \
    --year "$year" \
    --output "$output"
