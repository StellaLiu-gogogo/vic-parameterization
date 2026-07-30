#!/usr/bin/env bash
#SBATCH --job-name=route_constraints
#SBATCH --time=24:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --output=logs/routing_constraints_%j.out
#SBATCH --error=logs/routing_constraints_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${project}"
mkdir -p logs cache/routing/constraints/archives manifests/verification/routing
export PYTHONPATH="${project}:${project}/src"

conda run -n vic_global python tools/download_routing_constraints.py \
  --config configs/routing_constraints.yaml \
  --output-dir cache/routing/constraints/archives \
  --report manifests/verification/routing/routing_constraint_download.json
