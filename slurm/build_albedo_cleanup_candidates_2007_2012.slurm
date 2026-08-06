#!/bin/bash
#SBATCH --job-name=albedo-clean-dry
#SBATCH --array=2007-2012%6
#SBATCH --time=02:00:00
#SBATCH --mem=6G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_cleanup_candidate_%A_%a.out
#SBATCH --error=logs/albedo_cleanup_candidate_%A_%a.err

set -euo pipefail
year="${SLURM_ARRAY_TASK_ID}"
directory="manifests/verification/global_albedo_2003_2022/cleanup_candidates_v2"
candidate="${directory}/MCD43A3_${year}_raw_hdf_cleanup_candidate.json"
dry_run="${directory}/MCD43A3_${year}_raw_hdf_cleanup_dry_run.json"
for path in "$candidate" "$dry_run"; do
  [[ ! -e "$path" ]] || { echo "Refusing to overwrite $path" >&2; exit 1; }
done
conda run --no-capture-output -n vic_global python tools/build_albedo_cleanup_candidate.py \
  --year "$year" --root . --candidate "$candidate" --dry-run-report "$dry_run"
