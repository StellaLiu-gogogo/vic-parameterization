#!/usr/bin/env bash
#SBATCH --job-name=hi_o2_cv
#SBATCH --partition=main
#SBATCH --array=2003-2022%18
#SBATCH --time=01:00:00
#SBATCH --mem=12G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/option2_cv_%A_%a.out
#SBATCH --error=logs/human_impact/option2_cv_%A_%a.err

set -euo pipefail

year="${SLURM_ARRAY_TASK_ID}"
annual="work/human_impact/landuse_forcing_v5/coverage_VersionA_v5_${year}.nc"
snapshot_root="work/human_impact/mirca/management_v2"
output="outputs/human_impact/version_a/option2/monthly_landuse/v1/coverage_VersionA_Option2_${year}.nc"
manifest="manifests/human_impact/monthly_landuse_option2_v1/coverage_VersionA_Option2_${year}_v1.json"
report="manifests/human_impact/monthly_landuse_option2_v1/coverage_VersionA_Option2_${year}_v1_QA.json"

mkdir -p logs/human_impact "$(dirname "${output}")"
export PYTHONPATH="${PWD}/src"
conda run -n vic_global python tools/build_version_a_option2_monthly_landuse.py \
  --year "${year}" --annual "${annual}" --snapshot-root "${snapshot_root}" \
  --output "${output}" --manifest "${manifest}" --row-block 30
conda run -n vic_global python tools/audit_version_a_option2_monthly_landuse.py \
  --input "${output}" --annual "${annual}" --report "${report}"
