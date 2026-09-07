#!/bin/bash
#SBATCH --job-name=mf_ss_global
#SBATCH --output=logs/mf_ss_global_%j.out
#SBATCH --error=logs/mf_ss_global_%j.err
#SBATCH --time=48:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=120G
#SBATCH --partition=main

# Global MODFLOW 6 steady-state build + run on the VIC-WUR no-Greenland
# domain (1680 x 4320, 2 layers).
#
# Inputs are the ones wired into mf6_steady_state.py. Since 2026-09-07 those
# are the 41-year NAT-PCV products (GWM=TRUE arm), not the 2025 placeholders.
#
# The flags below reproduce the `gv2` configuration exactly (surfaces v2,
# top-source dem, confined, dvclose 0.1, rclose 100), so a run tagged
# differently is comparable to mf_ss_gv2_* cell by cell: the only thing that
# differs is the three hydrological inputs. `--surfaces` and `--top-source`
# are passed explicitly rather than left to the defaults so the report JSON
# records an intent, not an accident.
#
#   sbatch --export=ALL,SS_TAG=gv2p41 slurm/mf_steady_state_global.slurm
#
# Cost, measured on the 2026-08-22 global run: 8 min 55 s wall, 10 GB peak
# RSS, 4 cores; the MODFLOW solve itself is ~3 minutes, the rest is building
# the packages and flopy writing 1.8 GB of them. Tags are capped at 9
# characters: MODFLOW 6 rejects a model name longer than 16 and the script
# builds it as "mf6_ss_" + tag.

# conda's gdal-activate.sh references unset variables, so enable strict mode
# only after activation
source ~/.bashrc
conda activate vic_global
set -euo pipefail

cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
mkdir -p logs

TAG="${SS_TAG:-gv2p41}"
OUT="${SS_OUT:-/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/10mf_ss_rebuild}"
mkdir -p "$OUT"

echo "host=$(hostname) job=${SLURM_JOB_ID} start=$(date -Is)"
echo "commit=$(git rev-parse HEAD)  dirty=$(git status --porcelain | wc -l) file(s)"
echo "tag=$TAG out=$OUT"
grep -n "^RECHARGE_INPUT\|^DISCHARGE_INPUT\|^BANKFULL_DISCHARGE_INPUT\|^MF_SS_INPUTS" \
     scripts/modflow_steadystate/mf6_steady_state.py

if compgen -G "$OUT/mf_ss_${TAG}_*" > /dev/null; then
    echo "REFUSING: $OUT already holds mf_ss_${TAG}_* products; pick another SS_TAG." >&2
    exit 1
fi

python scripts/modflow_steadystate/mf6_steady_state.py \
    --output-root "$OUT" \
    --tag "$TAG" \
    --surfaces v2 \
    --top-source dem \
    --icelltype 0 \
    --dvclose 0.1 \
    --rclose 100
echo "mf_ss_global $TAG done $(date -Is)"
