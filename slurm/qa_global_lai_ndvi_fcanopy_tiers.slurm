#!/bin/bash -l
#SBATCH --job-name=veg-tier-qa
#SBATCH --array=0-2
#SBATCH --time=12:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=2
#SBATCH --output=logs/veg_tier_qa_%A_%a.out
#SBATCH --error=logs/veg_tier_qa_%A_%a.err

set -euo pipefail
cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_veg_tier_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_veg_tier_${SLURM_JOB_ID}"
export PYTHONPATH=src
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

variables=(lai ndvi fcanopy)
files=(
  MCD15A2H_dynamic_monthly_2003_2022.nc
  MOD13A1_dynamic_monthly_2003_2022.nc
  fcanopy_dynamic_monthly_2003_2022.nc
)
static_files=(
  MCD15A2H_static_climatology_2003_2022.nc
  MOD13A1_static_climatology_2003_2022.nc
  fcanopy_static_climatology_2003_2022.nc
)
variable="${variables[$SLURM_ARRAY_TASK_ID]}"
input="work/modis_regrid/global_timeseries/${files[$SLURM_ARRAY_TASK_ID]}"
static_input="work/modis_regrid/global_timeseries/${static_files[$SLURM_ARRAY_TASK_ID]}"

conda run --no-capture-output -n vic_global python \
  tools/qa_global_vegetation_tiers.py \
  --input "${input}" \
  --static-input "${static_input}" \
  --variable "${variable}" \
  --diagnostic-output \
    "diagnostics/netcdf/global_vegetation_tier_qa/${variable}_2003_2022.nc" \
  --report \
    "manifests/verification/global_timeseries/${variable}_tier_decision_2003_2022.json" \
  --figure-dir "figures/modis_global_vegetation_qa/${variable}" \
  --lat-block 24 --time-block 12 --plot-stride 4
