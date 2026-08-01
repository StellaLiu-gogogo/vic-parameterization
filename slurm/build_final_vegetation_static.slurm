#!/bin/bash
#SBATCH --job-name=veg-final-static
#SBATCH --array=0-2
#SBATCH --time=04:00:00
#SBATCH --mem=120G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/vegetation_final_static_%A_%a.out
#SBATCH --error=logs/vegetation_final_static_%A_%a.err
set -euo pipefail
products=(lai ndvi fcanopy); product=${products[$SLURM_ARRAY_TASK_ID]}
conda run --no-capture-output -n vic_global python tools/build_final_vegetation_static.py \
  --dynamic "outputs/vegetation/final_vic14/${product}_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc" \
  --product "$product" \
  --output "outputs/vegetation/final_vic14/${product}_VIC14_static_climatology_2003_2022_domain_nogl.nc" \
  --report "manifests/verification/global_timeseries/final_vic14_${product}_static_2003_2022.json"
