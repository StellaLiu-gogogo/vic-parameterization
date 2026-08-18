#!/bin/bash
#SBATCH --job-name=hi_lu_v5
#SBATCH --partition=main
#SBATCH --time=08:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/human_impact/landuse_forcing_v5_%j.out
#SBATCH --error=logs/human_impact/landuse_forcing_v5_%j.err

set -euo pipefail
export PYTHONPATH="$PWD/src"
PYTHON=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python
SOURCE_PATTERN='work/human_impact/version_a_cv16_barren_baseline_v5/HumanImpact_VersionA_Cv16_barren_baseline_v5_{year}_5min_domain_nogl.nc'
OUTPUT_ROOT=work/human_impact/landuse_forcing_v5
MANIFEST_ROOT=manifests/human_impact/landuse_forcing_v5
SPATIAL_QA="$MANIFEST_ROOT/crop_from_numerical_barren_spatial_QA.json"
mkdir -p logs/human_impact "$OUTPUT_ROOT" "$MANIFEST_ROOT"

# Refuse production unless crop-from-numerical-barren consistency QA passed.
"$PYTHON" -c \
  'import json,sys; p=json.load(open(sys.argv[1])); assert p["status"]=="pass"; assert p["maximum_provenance_error"]<=3e-7; assert p["maximum_barren_residual_error"]<=3e-7; assert p["maximum_cv_closure_error"]<=3e-7' \
  "$SPATIAL_QA"

for YEAR in $(seq 2003 2022); do
  SOURCE=${SOURCE_PATTERN/\{year\}/$YEAR}
  "$PYTHON" tools/build_version_a_landuse_forcing.py \
    --year "$YEAR" --source "$SOURCE" \
    --output "$OUTPUT_ROOT/coverage_VersionA_v5_${YEAR}.nc" \
    --manifest "$MANIFEST_ROOT/coverage_VersionA_v5_${YEAR}.json"
done

"$PYTHON" tools/accept_version_a_landuse_forcing.py \
  --root "$MANIFEST_ROOT" --expected-active-cells 2188551 \
  --filename-template 'coverage_VersionA_v5_{year}.json' \
  --scientific-definition 'Version-A v5 approved natural numerical-barren baseline; evidence-based annual Candidate-L crop may occupy numerical barren' \
  --output "$MANIFEST_ROOT/VersionA_v5_landuse_forcing_2003_2022_acceptance.json"
