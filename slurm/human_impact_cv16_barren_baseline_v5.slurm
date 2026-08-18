#!/bin/bash
#SBATCH --job-name=hi_cv16_v5
#SBATCH --partition=main
#SBATCH --time=12:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/human_impact/cv16_barren_baseline_v5_%j.out
#SBATCH --error=logs/human_impact/cv16_barren_baseline_v5_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
PYTHON=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python
DOMAIN=/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/domain/global/vic_global_5min_domain_nogl.nc
mkdir -p logs/human_impact work/human_impact/version_a_cv16_barren_baseline_v5 manifests/human_impact/landuse_forcing_v5

"$PYTHON" tools/build_version_a_cv16_barren_baseline.py \
  --natural-cv outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc \
  --domain "$DOMAIN" \
  --candidate-pattern 'work/human_impact/cropland_reconciliation/annual_candidate_L_v2/MODIS_MIRCA_v2_candidate_L_{year}_VIC14_domain_nogl.nc' \
  --split-pattern 'outputs/human_impact/crop_split_v2/MIRCA-OS_v2_candidate_L_crop_split_{year}_5min_domain_nogl.nc' \
  --mirca-root work/human_impact/mirca \
  --output-pattern 'work/human_impact/version_a_cv16_barren_baseline_v5/HumanImpact_VersionA_Cv16_barren_baseline_v5_{year}_5min_domain_nogl.nc' \
  --manifest manifests/human_impact/landuse_forcing_v5/Cv16_barren_baseline_v5_2003_2022.json

"$PYTHON" tools/audit_version_a_dynamic_landuse_interface.py \
  --pattern 'work/human_impact/version_a_cv16_barren_baseline_v5/HumanImpact_VersionA_Cv16_barren_baseline_v5_{year}_5min_domain_nogl.nc' \
  --output manifests/human_impact/landuse_forcing_v5/dynamic_union_v5.json
