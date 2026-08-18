#!/usr/bin/env bash
#SBATCH --job-name=hi_o2_bundle
#SBATCH --partition=main
#SBATCH --time=03:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/option2_bundle_%j.out
#SBATCH --error=logs/human_impact/option2_bundle_%j.err

set -euo pipefail

mother="outputs/natural/bundles/v1/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v1.nc"
vegetation="work/human_impact/monthly_landuse_option2_v1/HumanImpact_VersionA_Option2_static_vegetation_16class_v1.nc"
output="outputs/human_impact/version_a/option2/v1/vic_global_5min_HumanImpact_VersionA_Option2_16class_soil-v10_root-b_v1.nc"
manifest="manifests/human_impact/monthly_landuse_option2_v1/HumanImpact_VersionA_Option2_complete_bundle_v1.json"
report="manifests/human_impact/monthly_landuse_option2_v1/HumanImpact_VersionA_Option2_complete_bundle_v1_QA.json"

mkdir -p logs/human_impact "$(dirname "${output}")"
export PYTHONPATH="${PWD}/src"
conda run -n vic_global python tools/assemble_version_a_16class_bundle.py \
  --mother "${mother}" --vegetation "${vegetation}" \
  --output "${output}" --manifest "${manifest}"
conda run -n vic_global env PYTHONPATH="${PWD}/src:${PWD}/tools" \
  python tools/audit_version_a_complete_bundle.py \
  --bundle "${output}" --mother "${mother}" --vegetation "${vegetation}" \
  --report "${report}"
