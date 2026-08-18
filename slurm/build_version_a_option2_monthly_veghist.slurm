#!/usr/bin/env bash
#SBATCH --job-name=hi_o2_veghist
#SBATCH --partition=main
#SBATCH --array=2003-2022%18
#SBATCH --time=01:30:00
#SBATCH --mem=12G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/option2_veghist_%A_%a.out
#SBATCH --error=logs/human_impact/option2_veghist_%A_%a.err

set -euo pipefail

year="${SLURM_ARRAY_TASK_ID}"
static="work/human_impact/monthly_landuse_option2_v1/HumanImpact_VersionA_Option2_static_vegetation_16class_v1.nc"
output="outputs/human_impact/version_a/option2/monthly_veghist/v1/HumanImpact_VersionA_Option2_16class_monthly_veghist_${year}.nc"
manifest="manifests/human_impact/monthly_landuse_option2_v1/B7_Option2_monthly_veghist_${year}_v1.json"
report="manifests/human_impact/monthly_landuse_option2_v1/B7_Option2_monthly_veghist_${year}_v1_QA.json"

mkdir -p logs/human_impact "$(dirname "${output}")"
export PYTHONPATH="${PWD}/src"
conda run -n vic_global python tools/build_version_a_monthly_veghist_year.py \
  --year "${year}" --output "${output}" --manifest "${manifest}" \
  --static "${static}" --row-block 16
conda run -n vic_global python tools/audit_version_a_monthly_veghist_year.py \
  --input "${output}" --static "${static}" --report "${report}"
