#!/bin/bash
#SBATCH --job-name=vic-param-maps
#SBATCH --time=1-00:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=80G
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/vic_parameter_maps_%j.out
#SBATCH --error=logs/vic_parameter_maps_%j.err
#
# Cartopy maps of every lat/lon field in one VIC parameter file.
#
#   sbatch slurm/plot_vic_parameter_maps.slurm <param.nc> <output-dir>
#
# 80 GB was what the full legacy vic_global_5min_params_nogl.nc needed at
# stride 6 (job 40655342, 2026-06-22, 12 min). A single-variable run with
# --only needs far less; override with sbatch --mem=.
#
# History: moved from vic_coupled/Analysis/99_global_param/slurm_plot_global_params.sh
# (vic-coupled-workflow repository) on 2026-09-16; that launcher hardcoded the
# legacy parameter file and wrote into the vic_coupled analysis tree.

set -euo pipefail

PARAM_FILE="${1:?usage: sbatch $0 <param.nc> <output-dir> [extra plot args]}"
OUTPUT_DIR="${2:?usage: sbatch $0 <param.nc> <output-dir> [extra plot args]}"
shift 2

export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_vic_parameter_maps_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_vic_parameter_maps_${SLURM_JOB_ID}"
mkdir -p "${MPLCONFIGDIR}" "${XDG_CACHE_HOME}" "${OUTPUT_DIR}"

echo "START $(date -Is) host=$(hostname) param=${PARAM_FILE} out=${OUTPUT_DIR}"

conda run --no-capture-output -n vic_global python tools/plot_vic_parameter_maps.py \
  --param-file "${PARAM_FILE}" \
  --output-dir "${OUTPUT_DIR}" \
  --stride 6 \
  --max-subplots 20 \
  --dpi 170 \
  "$@"

echo "END $(date -Is)"
