#!/usr/bin/env bash
#SBATCH --job-name=route30s_mainstem
#SBATCH --time=04:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=24G
#SBATCH --output=logs/routing_mainstem_30s_%j.out
#SBATCH --error=logs/routing_mainstem_30s_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
direction="${project}/cache/routing/hydrosheds_v1_1/flow_direction/hyd_glo_dir_30s.tif"
accumulation="${project}/cache/routing/hydrosheds_v1_1/flow_accumulation/hyd_glo_acc_30s.tif"
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output="${project}/work/routing/routing_hydrosheds30s_mainstem_5min_topology_nogl.nc"
report="${project}/diagnostics/tables/routing_hydrosheds30s_mainstem_5min_report.json"

cd "${project}"
mkdir -p logs work/routing diagnostics/tables
source /home/WUR/liu297/miniconda3/etc/profile.d/conda.sh
conda activate vic_global
export PYTHONPATH="${project}/src"

python tools/build_routing_mainstem_30s.py \
  --direction "${direction}" \
  --accumulation "${accumulation}" \
  --domain "${domain}" \
  --output "${output}" \
  --report "${report}" \
  --coarse-block-rows 40 \
  --max-steps 400 \
  --compression-level 4
