#!/bin/bash
#SBATCH --job-name=hi_crop_a2
#SBATCH --partition=main
#SBATCH --time=18:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/human_impact/a2_dynamic_crop_tiles_%j.out
#SBATCH --error=logs/human_impact/a2_dynamic_crop_tiles_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
CONDA=/home/WUR/liu297/miniconda3/condabin/conda
PARENT=work/human_impact/crop_canopy/CandidateL_v2_parent_crop_canopy_A1_dynamic_2003_2022.nc
OUTPUT=work/human_impact/crop_canopy/HumanImpact_VersionA_A2_crop_tiles_dynamic_2003_2022.nc
mkdir -p logs/human_impact manifests/human_impact/crop_canopy

"$CONDA" run --no-capture-output -n vic_global python tools/build_version_a_crop_tiles_dynamic.py \
  --parent "$PARENT" --output "$OUTPUT" \
  --manifest manifests/human_impact/crop_canopy/A2_dynamic_crop_tiles_2003_2022.json

"$CONDA" run --no-capture-output -n vic_global python tools/audit_version_a_crop_tiles_dynamic.py \
  --parent "$PARENT" --tiles "$OUTPUT" \
  --split-pattern 'outputs/human_impact/crop_split_v2/MIRCA-OS_v2_candidate_L_crop_split_{year}_5min_domain_nogl.nc' \
  --report manifests/human_impact/crop_canopy/A2_dynamic_crop_tiles_full_QA.json
