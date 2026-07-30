#!/usr/bin/env bash
#SBATCH --job-name=route_constraints
#SBATCH --time=06:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --output=logs/prepare_routing_constraint_data_%j.out
#SBATCH --error=logs/prepare_routing_constraint_data_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
archives="${project}/cache/routing/constraints/archives"
stamp="${SLURM_JOB_ID}"
output="${project}/cache/routing/constraints/extracted_${stamp}"
manifest="${project}/manifests/verification/routing/constraints_${stamp}.json"

cd "${project}"
mkdir -p logs
export PYTHONPATH="${project}/src:${project}"

conda run -n vic_global python tools/prepare_routing_constraint_data.py \
  --archive-dir "${archives}" \
  --output-dir "${output}" \
  --manifest "${manifest}"
