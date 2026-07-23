#!/bin/bash
#SBATCH --job-name=albedo-year-agg
#SBATCH --time=08:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_aggregate_%j.out
#SBATCH --error=logs/albedo_year_aggregate_%j.err

set -euo pipefail
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_MCD43A3_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python tools/aggregate_continuous_year_pilot.py \
  --product MCD43A3 --year 2003 --tile h18v03 \
  --raw-root cache/pilot_2003_h18v03 --mcd12-root cache/raw \
  --output work/modis_regrid/continuous_year_pilot/MCD43A3_2003_h18v03_monthly.nc \
  --map-dir diagnostics/maps/continuous_year_pilot/MCD43A3_2003_h18v03 \
  --report manifests/verification/continuous_year_pilot/MCD43A3_2003_h18v03.json \
  --oversample 20
