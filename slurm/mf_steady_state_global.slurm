#!/bin/bash
#SBATCH --job-name=mf_ss_global
#SBATCH --output=logs/mf_ss_global_%j.out
#SBATCH --error=logs/mf_ss_global_%j.err
#SBATCH --time=48:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=120G
#SBATCH --partition=main

# Global MODFLOW 6 steady-state build + run on the VIC-WUR no-Greenland
# domain (1680 x 4320, 2 layers). Inputs are the placeholder 1979-2010/2018
# VIC products until the final 30-year products are ready (edit the paths at
# the top of mf6_steady_state.py to swap them in).

# conda's gdal-activate.sh references unset variables, so enable strict mode
# only after activation
source ~/.bashrc
conda activate vic_global
set -euo pipefail

cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter

OUT=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/10mf_ss_rebuild
mkdir -p "$OUT"

python scripts/modflow_steadystate/mf6_steady_state.py \
    --output-root "$OUT" \
    --tag global \
    --icelltype 0 \
    --dvclose 0.1 \
    --rclose 100
