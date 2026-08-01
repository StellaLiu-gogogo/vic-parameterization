#!/bin/bash
#SBATCH --job-name=veg-final-maps
#SBATCH --array=0-2
#SBATCH --time=08:00:00
#SBATCH --mem=180G
#SBATCH --cpus-per-task=2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/vegetation_final_maps_%A_%a.out
#SBATCH --error=logs/vegetation_final_maps_%A_%a.err
set -euo pipefail
products=(lai ndvi fcanopy); product=${products[$SLURM_ARRAY_TASK_ID]}
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_veg_final_maps_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_veg_final_maps_${SLURM_JOB_ID}"
conda run --no-capture-output -n vic_global python tools/plot_final_vegetation_acceptance.py \
  --product "$product" \
  --dynamic "outputs/vegetation/final_vic14/${product}_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc" \
  --static "outputs/vegetation/final_vic14/${product}_VIC14_static_climatology_2003_2022_domain_nogl.nc" \
  --static-cv work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --figure-root figures/final_vegetation_acceptance_vic14 \
  --report "manifests/verification/global_timeseries/final_vic14_${product}_acceptance_figure_inventory.json" \
  --stride 4
