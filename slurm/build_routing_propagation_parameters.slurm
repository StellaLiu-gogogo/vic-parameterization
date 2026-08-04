#!/bin/bash -l
#SBATCH --job-name=routing_propagation
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/logs/routing_propagation_%j.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/logs/routing_propagation_%j.err
#SBATCH --time=12:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=96G
#SBATCH --qos=std

set -euo pipefail

: "${ROUTING_TOPOLOGY:?reviewed 5min topology NetCDF is required}"
: "${ROUTING_OUTPUT:?new output path is required}"

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
slope=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/slope/hydrosheds_slope_30s_m_per_m_5min_domain_nogl.nc
uh=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/Final_clean/data/dimensionless_unitHydrograph.csv

test -s "$ROUTING_TOPOLOGY"
test -s "$slope"
test -s "$uh"
test ! -e "$ROUTING_OUTPUT"
mkdir -p "$project/work/routing/logs"

cd "$project"
export PYTHONPATH="${project}/src:${project}"
conda run -n vic_global python tools/build_routing_propagation_parameters.py \
  --topology "$ROUTING_TOPOLOGY" \
  --slope "$slope" \
  --uh-table "$uh" \
  --output "$ROUTING_OUTPUT" \
  --slope-floor 1e-5 \
  --min-tp 1000 \
  --velocity 1 \
  --diffusion 2000 \
  --rout-steps 24 \
  --rout-ndays 2 \
  --compression 7
