#!/bin/bash
#SBATCH --job-name=dam_params
#SBATCH --output=logs/dams/build_dam_parameter_candidate_%j.txt
#SBATCH --time=02:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=2
#SBATCH --partition=main

# Full dam parameter pipeline: discharge climatology -> tier tables -> one
# parameter NetCDF per tier -> acceptance audit -> comparison table.
#
#   sbatch slurm/build_dam_parameter_candidate.slurm
#   sbatch slurm/build_dam_parameter_candidate.slurm T3_extended

set -euo pipefail

REPO=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
PY=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python
TIERS=${@:-"T1_core T2_standard T3_extended T4_dense"}

cd "$REPO"
mkdir -p logs/dams
export PYTHONPATH="$REPO/src"

if [ ! -f data/dams/mean_discharge_5min_1979-2010.nc ]; then
    $PY tools/build_dam_mean_discharge.py
fi

$PY tools/build_dam_tier_tables.py --tiers $TIERS --overwrite

for tier in $TIERS; do
    $PY tools/build_dam_parameter_candidate.py --tier "$tier" --overwrite
    $PY tools/audit_dam_parameter_candidate.py \
        --input-nc "outputs/human_impact/dam_parameter_candidate_v1/${tier}/dam_params_5min_${tier}.nc" \
        --sample 400 \
        --json-out "manifests/human_impact/dams/${tier}_acceptance.json"
done

$PY tools/compare_dam_parameter_tiers.py --tiers $TIERS --maps
