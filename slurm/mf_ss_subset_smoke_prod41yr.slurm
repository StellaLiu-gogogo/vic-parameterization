#!/bin/bash
#SBATCH --job-name=mf_ss_smoke
#SBATCH --output=logs/mf_ss_smoke_%j.out
#SBATCH --error=logs/mf_ss_smoke_%j.err
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=60G
#SBATCH --partition=main

# Subset smoke test of the MODFLOW 6 steady state, used to prove that the
# three VIC-WUR hydrological inputs are read, unit-consistent and on the
# right grid. NOT a science run: the subset edges become no-flow.
#
# MODFLOW 6 caps a model name at 16 characters and the script builds it as
# "mf6_ss_" + tag, so the tag must be at most 9 characters: "prod41_smoke"
# fails at run time with INVALID MODEL NAME (seen on job 42638433).
#
# The tag is passed in so the same script runs the baseline (placeholder
# inputs, before the path swap) and the new one (41-year NAT-PCV products):
#   sbatch --export=ALL,SMOKE_TAG=phsmoke  slurm/mf_ss_subset_smoke_prod41yr.slurm
#   sbatch --export=ALL,SMOKE_TAG=p41smoke slurm/mf_ss_subset_smoke_prod41yr.slurm
# Default region 45..52 N, 5 W..10 E (Seine/Meuse/Rhine/upper Rhone).

# conda's gdal-activate.sh references unset variables, so enable strict mode
# only after activation
source ~/.bashrc
conda activate vic_global
set -euo pipefail

cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
mkdir -p logs

TAG="${SMOKE_TAG:-p41smoke}"
SUBSET="${SMOKE_SUBSET:-45,52,-5,10}"
OUT="${SMOKE_OUT:-/lustre/scratch/WUR/ESG/liu297/mf_ss_smoke}"
mkdir -p "$OUT"

echo "host=$(hostname) job=${SLURM_JOB_ID} start=$(date -Is)"
echo "commit=$(git rev-parse HEAD)  dirty=$(git status --porcelain | wc -l) file(s)"
echo "tag=$TAG subset=$SUBSET out=$OUT"
grep -n "^RECHARGE_INPUT\|^DISCHARGE_INPUT\|^BANKFULL_DISCHARGE_INPUT" \
     scripts/modflow_steadystate/mf6_steady_state.py

python scripts/modflow_steadystate/mf6_steady_state.py \
    --output-root "$OUT" \
    --tag "$TAG" \
    --subset "$SUBSET" \
    --surfaces v2 \
    --top-source dem \
    --icelltype 0 \
    --dvclose 0.1 \
    --rclose 100
echo "mf_ss_smoke $TAG done $(date -Is)"
