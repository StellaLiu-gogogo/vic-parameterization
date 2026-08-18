#!/bin/bash
#SBATCH --job-name=hi_crop_a3
#SBATCH --partition=main
#SBATCH --time=12:00:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=2
#SBATCH --output=logs/human_impact/a3_crop_static_%j.out
#SBATCH --error=logs/human_impact/a3_crop_static_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
CONDA=/home/WUR/liu297/miniconda3/condabin/conda
A2=work/human_impact/crop_canopy/HumanImpact_VersionA_A2_crop_tiles_dynamic_2003_2022.nc
CONTRACT=configs/human_impact/version_a_crop_static_v1.yaml
OUTPUT=work/human_impact/crop_static/HumanImpact_VersionA_A3_crop_static_v1.nc
MANIFEST=manifests/human_impact/crop_static/A3_crop_static_v1_QA.json
mkdir -p logs/human_impact work/human_impact/crop_static manifests/human_impact/crop_static

"$CONDA" run --no-capture-output -n vic_global python tools/build_version_a_crop_static.py \
  --a2 "$A2" --contract "$CONTRACT" --output "$OUTPUT" --manifest "$MANIFEST"
