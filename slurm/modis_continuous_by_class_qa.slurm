#!/bin/bash
#SBATCH --job-name=modis-class-qa
#SBATCH --time=01:00:00
#SBATCH --mem=6G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/modis_class_qa_%A_%a.out
#SBATCH --error=logs/modis_class_qa_%A_%a.err

set -euo pipefail

case "$SLURM_ARRAY_TASK_ID" in
  0)
    product=MCD15A2H_LAI
    input=cache/qa_continuous/MCD15A2H/MCD15A2H.A2003001.h18v03.061.2020085220252.hdf
    ;;
  1)
    product=MCD43A3_WSA
    input=cache/qa_continuous/MCD43A3/MCD43A3.A2003001.h18v03.061.2020104120449.hdf
    ;;
  2)
    product=MOD13A1_NDVI
    input=cache/qa_continuous/MOD13A1/MOD13A1.A2003001.h18v03.061.2020090092626.hdf
    ;;
esac

land_cover=cache/raw/MCD12Q1/2003/h18v03/MCD12Q1.A2003001.h18v03.061.2022151162731.hdf
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python -m vic_parameter.modis.class_conditioned_cli \
  --input "$input" \
  --land-cover "$land_cover" \
  --product "$product" \
  --oversample 20 \
  --output "work/modis_regrid/qa_continuous/${product}_2003001_h18v03_os20_v2.nc" \
  --map "diagnostics/maps/qa_continuous/${product}_2003001_h18v03_os20_v2.png"
