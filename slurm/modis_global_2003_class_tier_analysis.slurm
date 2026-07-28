#!/bin/bash
#SBATCH --job-name=cont-class-tier
#SBATCH --array=0-1
#SBATCH --time=02:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_class_tier_%A_%a.out
#SBATCH --error=logs/continuous_class_tier_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product="${products[$SLURM_ARRAY_TASK_ID]}"
report="manifests/verification/global_2003/class_tier/${product}_2003_class_tier.json"
figure="figures/modis_global_2003/${product}/${product}_2003_class_tier_heatmaps.png"

if [[ -s "$report" && -s "$figure" ]]; then
  echo "Validated class-tier report and figure already exist; skipping ${product}"
  exit 0
fi
if [[ -e "$report" || -e "$figure" ]]; then
  echo "Incomplete class-tier report/figure pair for ${product}; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
export MPLCONFIGDIR=work/matplotlib_cache
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python \
  tools/analyze_global_continuous_by_class.py \
  --mosaic "work/modis_regrid/global_2003/mosaic/${product}_2003_global_monthly.nc" \
  --cv work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc \
  --domain ../01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc \
  --year 2003 \
  --report "$report" \
  --figure "$figure"
