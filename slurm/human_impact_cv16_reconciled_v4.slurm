#!/bin/bash
#SBATCH --job-name=hi_cv16_v4
#SBATCH --partition=main
#SBATCH --time=18:00:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=16
#SBATCH --output=logs/human_impact/cv16_reconciled_v4_%j.out
#SBATCH --error=logs/human_impact/cv16_reconciled_v4_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
CONDA=/home/WUR/liu297/miniconda3/condabin/conda
DOMAIN=/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/domain/global/vic_global_5min_domain_nogl.nc

mkdir -p logs/human_impact work/human_impact/version_a_cv16_reconciled_v4 manifests/human_impact/landuse_forcing_v4

"$CONDA" run --no-capture-output -n vic_global python tools/build_version_a_cv16_reconciled.py \
  --domain "$DOMAIN" \
  --candidate-pattern 'work/human_impact/cropland_reconciliation/annual_candidate_L_v2/MODIS_MIRCA_v2_candidate_L_{year}_VIC14_domain_nogl.nc' \
  --split-pattern 'outputs/human_impact/crop_split_v2/MIRCA-OS_v2_candidate_L_crop_split_{year}_5min_domain_nogl.nc' \
  --mirca-root work/human_impact/mirca \
  --output-pattern 'work/human_impact/version_a_cv16_reconciled_v4/HumanImpact_VersionA_Cv16_reconciled_v4_{year}_5min_domain_nogl.nc' \
  --manifest manifests/human_impact/landuse_forcing_v4/Cv16_reconciled_v4_2003_2022.json

"$CONDA" run --no-capture-output -n vic_global python tools/audit_version_a_dynamic_landuse_interface.py \
  --pattern 'work/human_impact/version_a_cv16_reconciled_v4/HumanImpact_VersionA_Cv16_reconciled_v4_{year}_5min_domain_nogl.nc' \
  --output manifests/human_impact/landuse_forcing_v4/dynamic_union_v4.json

"$CONDA" run --no-capture-output -n vic_global python tools/audit_plot_version_a_cv16_reconciled.py \
  --pattern 'work/human_impact/version_a_cv16_reconciled_v4/HumanImpact_VersionA_Cv16_reconciled_v4_{year}_5min_domain_nogl.nc' \
  --figure figures/human_impact/version_a_cv16_reconciled_v4_provenance.png \
  --report manifests/human_impact/landuse_forcing_v4/Cv16_reconciled_v4_provenance_QA.json
