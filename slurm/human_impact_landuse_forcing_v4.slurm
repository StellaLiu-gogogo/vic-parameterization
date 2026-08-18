#!/bin/bash
#SBATCH --job-name=hi_lu_v4
#SBATCH --partition=main
#SBATCH --time=08:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/human_impact/landuse_forcing_v4_%j.out
#SBATCH --error=logs/human_impact/landuse_forcing_v4_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
CONDA=/home/WUR/liu297/miniconda3/condabin/conda
SOURCE_PATTERN='work/human_impact/version_a_cv16_reconciled_v4/HumanImpact_VersionA_Cv16_reconciled_v4_{year}_5min_domain_nogl.nc'
OUTPUT_ROOT=work/human_impact/landuse_forcing_v4
MANIFEST_ROOT=manifests/human_impact/landuse_forcing_v4
mkdir -p logs/human_impact "$OUTPUT_ROOT" "$MANIFEST_ROOT"

# This is a release-blocking check, not a diagnostic statistic.
INVARIANCE_QA="$MANIFEST_ROOT/Cv16_reconciled_v4_climatology_invariance_QA.json"
if [[ -e "$INVARIANCE_QA" ]]; then
  "$CONDA" run --no-capture-output -n vic_global python -c \
    'import json,sys; p=json.load(open(sys.argv[1])); assert p["status"]=="pass"; assert p["persistent_fallback_cells"]==13529; assert p["maximum_normalized_natural_composition_change"]<=3e-7; assert p["maximum_donor_distance_change_km"]==0; assert p["maximum_independent_cv_closure_error"]<=3e-7' \
    "$INVARIANCE_QA"
else
  "$CONDA" run --no-capture-output -n vic_global python tools/audit_version_a_cv16_climatology.py \
    --pattern "$SOURCE_PATTERN" --output "$INVARIANCE_QA"
fi

for YEAR in $(seq 2003 2022); do
  SOURCE=${SOURCE_PATTERN/\{year\}/$YEAR}
  "$CONDA" run --no-capture-output -n vic_global python tools/build_version_a_landuse_forcing.py \
    --year "$YEAR" --source "$SOURCE" \
    --output "$OUTPUT_ROOT/coverage_VersionA_v4_${YEAR}.nc" \
    --manifest "$MANIFEST_ROOT/coverage_VersionA_v4_${YEAR}.json"
done

"$CONDA" run --no-capture-output -n vic_global python tools/accept_version_a_landuse_forcing.py \
  --root "$MANIFEST_ROOT" --expected-active-cells 2188551 \
  --output "$MANIFEST_ROOT/VersionA_v4_landuse_forcing_2003_2022_acceptance.json"
