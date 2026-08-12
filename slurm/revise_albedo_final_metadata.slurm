#!/bin/bash
#SBATCH --job-name=albedo-final-metadata
#SBATCH --time=06:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_final_metadata_%j.out
#SBATCH --error=logs/albedo_final_metadata_%j.err
set -euo pipefail
conda run --no-capture-output -n vic_global python tools/revise_albedo_final_metadata.py \
  --dynamic outputs/vegetation/final_vic14/albedo_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc \
  --static outputs/vegetation/final_vic14/albedo_VIC14_static_climatology_2003_2022_domain_nogl.nc \
  --final-report manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_final_2003_2022.json \
  --replacement-record manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_final_metadata_replacement_2003_2022.json
