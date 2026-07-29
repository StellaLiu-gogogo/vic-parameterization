#!/bin/bash
#SBATCH --job-name=cont-multiyear-qa
#SBATCH --array=0-37%4
#SBATCH --time=04:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_qa_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_qa_%A_%a.err

set -euo pipefail
products=(MCD15A2H MOD13A1)
product_index=$((SLURM_ARRAY_TASK_ID / 19))
year_index=$((SLURM_ARRAY_TASK_ID % 19))
product="${products[$product_index]}"
year=$((2004 + year_index))
input="work/modis_regrid/global_2004_2022/mosaic/${product}_${year}_global_monthly.nc"
diagnostic="work/modis_regrid/global_2004_2022/qa/${product}_${year}_global_qa.nc"
report="manifests/verification/global_2004_2022/mosaic/${product}_${year}_global_qa.json"
figure_dir="figures/modis_global_2004_2022/${product}/${year}"

test -s "$input"
if [[ -s "$diagnostic" && -s "$report" ]]; then exit 0; fi
if [[ -e "$diagnostic" || -e "$report" ]]; then
  echo "Incomplete QA pair; refusing overwrite" >&2; exit 1
fi
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_${product}_${year}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python tools/qa_global_continuous_mosaic.py \
  --input "$input" --diagnostic-output "$diagnostic" --report "$report" \
  --figure-dir "$figure_dir"
