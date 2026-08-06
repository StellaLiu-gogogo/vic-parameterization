#!/usr/bin/env bash

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${project}"
mkdir -p logs/soil/global_predictors logs/soil/global_build

predictor_job=$(sbatch --parsable slurm/soil/soilgrids_global_predictors_candidate_v1.slurm)
build_job=$(sbatch --parsable --dependency="afterok:${predictor_job}" \
  slurm/soil/soilgrids_global_build_qa_candidate_v1.slurm)
printf 'predictor_job=%s\nbuild_job=%s\n' "${predictor_job}" "${build_job}"
