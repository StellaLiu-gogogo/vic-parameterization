#!/usr/bin/env bash
#SBATCH --job-name=route_file_decomp
#SBATCH --time=01:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=32G
#SBATCH --output=logs/build_routing_file_decomposition_%j.out
#SBATCH --error=logs/build_routing_file_decomposition_%j.err

set -euo pipefail
: "${ROUTING_FILE_DECOMP_ROUTING:?routing file is required}"
: "${ROUTING_FILE_DECOMP_OUTPUT:?new decomposition file is required}"
: "${ROUTING_FILE_DECOMP_REPORT:?new report path is required}"
: "${ROUTING_FILE_DECOMP_GROUPS:=256}"

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${project}"
export PYTHONPATH="${project}/src:${project}"
conda run -n vic_global python tools/build_routing_file_decomposition.py \
  --routing "${ROUTING_FILE_DECOMP_ROUTING}" \
  --output "${ROUTING_FILE_DECOMP_OUTPUT}" \
  --report "${ROUTING_FILE_DECOMP_REPORT}" \
  --groups "${ROUTING_FILE_DECOMP_GROUPS}"
