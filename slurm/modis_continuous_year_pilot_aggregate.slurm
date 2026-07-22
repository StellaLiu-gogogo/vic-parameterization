#!/bin/bash
#SBATCH --job-name=cont-year-agg
#SBATCH --array=0-1
#SBATCH --time=04:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_year_aggregate_%A_%a.out
#SBATCH --error=logs/continuous_year_aggregate_%A_%a.err

set -euo pipefail
products=(MCD15A2H MOD13A1)
product="${products[$SLURM_ARRAY_TASK_ID]}"
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_${product}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python tools/aggregate_continuous_year_pilot.py \
  --product "$product" --year 2003 --tile h18v03 \
  --raw-root cache/pilot_2003_h18v03 --mcd12-root cache/raw \
  --output "work/modis_regrid/continuous_year_pilot/${product}_2003_h18v03_monthly.nc" \
  --map-dir "diagnostics/maps/continuous_year_pilot/${product}_2003_h18v03" \
  --report "manifests/verification/continuous_year_pilot/${product}_2003_h18v03.json" \
  --oversample 20
