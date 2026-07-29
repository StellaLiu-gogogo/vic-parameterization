#!/bin/bash
#SBATCH --job-name=routing-breach-summary
#SBATCH --time=01:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/routing_breach_summary_%j.out
#SBATCH --error=logs/routing_breach_summary_%j.err

set -euo pipefail
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_routing_breach_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/cache_routing_breach_${SLURM_JOB_ID}"
mkdir -p "${MPLCONFIGDIR}" "${XDG_CACHE_HOME}"

conda run --no-capture-output -n vic_global python \
  tools/summarize_breach_sensitivity_pilot.py \
  --cases manifests/experiments/routing_breach_sensitivity_cases.csv \
  --regions manifests/experiments/routing_breach_pilot_regions.csv \
  --report-root diagnostics/routing_breach_sensitivity/pilot \
  --work-root work/routing_breach_sensitivity/pilot \
  --output-csv diagnostics/routing_breach_sensitivity/pilot_summary.csv \
  --output-json diagnostics/routing_breach_sensitivity/pilot_summary.json \
  --output-figure figures/routing/breach_sensitivity/pilot_summary.png
