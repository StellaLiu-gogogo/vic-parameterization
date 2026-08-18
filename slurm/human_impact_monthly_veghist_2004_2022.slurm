#!/usr/bin/env bash
#SBATCH --job-name=hi_monthly_veg
#SBATCH --partition=main
#SBATCH --array=2004-2022%18
#SBATCH --time=01:00:00
#SBATCH --mem=12G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/monthly_veghist_%A_%a.out
#SBATCH --error=logs/human_impact/monthly_veghist_%A_%a.err

set -euo pipefail

year="${SLURM_ARRAY_TASK_ID}"
output="outputs/human_impact/version_a/monthly_veghist/v1/HumanImpact_VersionA_16class_monthly_veghist_${year}.nc"
manifest="manifests/human_impact/version_a_16class/B7_monthly_veghist_${year}_v1.json"
report="manifests/human_impact/version_a_16class/B7_monthly_veghist_${year}_v1_QA.json"
static="work/human_impact/version_a_16class/HumanImpact_VersionA_B4_static_vegetation_16class_v4.nc"

export PYTHONPATH="${PWD}/src"
conda run -n vic_global python tools/build_version_a_monthly_veghist_year.py \
  --year "${year}" --output "${output}" --manifest "${manifest}" --row-block 16
conda run -n vic_global python tools/audit_version_a_monthly_veghist_year.py \
  --input "${output}" --static "${static}" --report "${report}"
