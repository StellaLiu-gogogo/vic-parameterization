#!/bin/bash
#SBATCH --job-name=albedo-method-qa
#SBATCH --time=01:00:00
#SBATCH --mem=6G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-3
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_method_qa_%A_%a.out
#SBATCH --error=logs/albedo_method_qa_%A_%a.err

set -euo pipefail
tiles=(h10v08 h17v00 h18v03 h21v06)
tile="${tiles[$SLURM_ARRAY_TASK_ID]}"
albedo_files=(cache/qa_continuous_matrix/MCD43A3/2003/"$tile"/*.hdf)
lai_files=(cache/qa_continuous_matrix/MCD15A2H/2003/"$tile"/*.hdf)
land_cover_files=(cache/raw/MCD12Q1/2003/"$tile"/*.hdf)
own_files=(work/modis_regrid/qa_continuous_matrix/MCD43A3_WSA_2003185_"$tile"_os20.nc)
[ "${#albedo_files[@]}" -eq 1 ] || { echo "Expected one albedo file" >&2; exit 2; }
[ "${#lai_files[@]}" -eq 1 ] || { echo "Expected one LAI file" >&2; exit 2; }
[ "${#land_cover_files[@]}" -eq 1 ] || { echo "Expected one MCD12Q1 file" >&2; exit 2; }
[ "${#own_files[@]}" -eq 1 ] || { echo "Expected one own-QA file" >&2; exit 2; }
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/compare_albedo_methods.py \
  --albedo "${albedo_files[0]}" --lai "${lai_files[0]}" \
  --land-cover "${land_cover_files[0]}" --own-qa "${own_files[0]}" \
  --output "work/modis_regrid/qa_albedo_methods/albedo_methods_2003185_${tile}_os20.nc" \
  --map "diagnostics/maps/qa_albedo_methods/albedo_methods_2003185_${tile}_os20.png" \
  --report "manifests/verification/qa_albedo_methods/albedo_methods_2003185_${tile}_os20.json" \
  --oversample 20
