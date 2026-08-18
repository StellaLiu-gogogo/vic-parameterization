#!/bin/bash
#SBATCH --job-name=hi_crop_qa
#SBATCH --partition=main
#SBATCH --time=04:00:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/human_impact/a0_a1_qa_%j.out
#SBATCH --error=logs/human_impact/a0_a1_qa_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
CONDA=/home/WUR/liu297/miniconda3/condabin/conda

mkdir -p figures/human_impact/crop_canopy manifests/human_impact/crop_canopy
"$CONDA" run --no-capture-output -n vic_global python tools/audit_plot_candidate_l_parent_crop_canopy.py \
  --coverage work/human_impact/crop_canopy/CandidateL_v2_crop_canopy_A0_coverage_2003_2022.nc \
  --canopy work/human_impact/crop_canopy/CandidateL_v2_parent_crop_canopy_A1_dynamic_2003_2022.nc \
  --figure-dir figures/human_impact/crop_canopy \
  --report manifests/human_impact/crop_canopy/A0_A1_full_QA.json
