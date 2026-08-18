#!/bin/bash
#SBATCH --job-name=hi_lu_force
#SBATCH --partition=main
#SBATCH --array=2003-2022%5
#SBATCH --time=04:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/human_impact/landuse_forcing_%A_%a.out
#SBATCH --error=logs/human_impact/landuse_forcing_%A_%a.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
CONDA=/home/WUR/liu297/miniconda3/condabin/conda
YEAR=$SLURM_ARRAY_TASK_ID
SOURCE=work/human_impact/version_a_cv16/HumanImpact_VersionA_Cv16_${YEAR}_5min_domain_nogl.nc
OUTPUT=work/human_impact/landuse_forcing_v2/coverage_VersionA_${YEAR}.nc
MANIFEST=manifests/human_impact/landuse_forcing_v2/coverage_VersionA_${YEAR}.json
mkdir -p logs/human_impact work/human_impact/landuse_forcing_v2 manifests/human_impact/landuse_forcing_v2

"$CONDA" run --no-capture-output -n vic_global python tools/build_version_a_landuse_forcing.py \
  --year "$YEAR" --source "$SOURCE" --output "$OUTPUT" --manifest "$MANIFEST"
