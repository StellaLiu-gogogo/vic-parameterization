#!/usr/bin/env bash
#SBATCH --job-name=hi_o2_static
#SBATCH --partition=main
#SBATCH --time=02:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=18
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/option2_static_union_%j.out
#SBATCH --error=logs/human_impact/option2_static_union_%j.err

set -euo pipefail

export PYTHONPATH="${PWD}/src"
mkdir -p logs/human_impact
conda run -n vic_global python tools/expand_version_a_option2_static_vegetation.py \
  --source work/human_impact/version_a_16class/HumanImpact_VersionA_B4_static_vegetation_16class_v4.nc \
  --allocation work/human_impact/monthly_landuse_option2_v1/HumanImpact_VersionA_Option2_union_allocation_v2.nc \
  --output work/human_impact/monthly_landuse_option2_v1/HumanImpact_VersionA_Option2_static_vegetation_16class_v1.nc \
  --manifest manifests/human_impact/monthly_landuse_option2_v1/HumanImpact_VersionA_Option2_static_vegetation_16class_v1.json \
  --workers "${SLURM_CPUS_PER_TASK}"
