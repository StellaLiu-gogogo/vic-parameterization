#!/bin/bash
#SBATCH --job-name=hi_v5_bareqa
#SBATCH --partition=main
#SBATCH --time=02:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=2
#SBATCH --output=logs/human_impact/audit_barren_crop_v5_%j.out
#SBATCH --error=logs/human_impact/audit_barren_crop_v5_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
export MPLCONFIGDIR="${TMPDIR:-/tmp}/matplotlib-$SLURM_JOB_ID"
mkdir -p "$MPLCONFIGDIR" figures/human_impact manifests/human_impact/landuse_forcing_v5
/home/WUR/liu297/miniconda3/envs/vic_global/bin/python tools/audit_plot_version_a_barren_crop.py \
  --pattern 'work/human_impact/version_a_cv16_barren_baseline_v5/HumanImpact_VersionA_Cv16_barren_baseline_v5_{year}_5min_domain_nogl.nc' \
  --domain /lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/domain/global/vic_global_5min_domain_nogl.nc \
  --figure figures/human_impact/version_a_v5_crop_from_numerical_barren_2003_2022.png \
  --report manifests/human_impact/landuse_forcing_v5/crop_from_numerical_barren_spatial_QA.json
