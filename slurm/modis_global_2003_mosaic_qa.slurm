#!/bin/bash
#SBATCH --job-name=cont-global-qa
#SBATCH --array=0-1
#SBATCH --time=04:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_global_mosaic_qa_%A_%a.out
#SBATCH --error=logs/continuous_global_mosaic_qa_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product="${products[$SLURM_ARRAY_TASK_ID]}"
input="work/modis_regrid/global_2003/mosaic/${product}_2003_global_monthly.nc"
diagnostic="work/modis_regrid/global_2003/qa/${product}_2003_global_qa.nc"
report="manifests/verification/global_2003/mosaic/${product}_2003_global_qa.json"
figure_dir="figures/modis_global_2003/${product}"

test -s "$input"
if [[ -s "$diagnostic" && -s "$report" ]]; then
  echo "Validated diagnostic and report already exist; skipping ${product}"
  exit 0
fi
if [[ -e "$diagnostic" || -e "$report" ]]; then
  echo "Incomplete diagnostic/report pair for ${product}; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
export MPLCONFIGDIR=work/matplotlib_cache
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python tools/qa_global_continuous_mosaic.py \
  --input "$input" \
  --diagnostic-output "$diagnostic" \
  --report "$report" \
  --figure-dir "$figure_dir"
