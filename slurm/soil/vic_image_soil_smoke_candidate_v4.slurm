#!/usr/bin/env bash
#SBATCH --job-name=soil_vic_smoke_v4
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --ntasks=16
#SBATCH --cpus-per-task=1
#SBATCH --mem=320G
#SBATCH --output=logs/soil/vic_image_smoke_v4/%x_%j.out
#SBATCH --error=logs/soil/vic_image_smoke_v4/%x_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
coupled=/lustre/nobackup/WUR/ESG/liu297/vic_coupled
vic_exe=${coupled}/VIC/vic/drivers/image/vic_image.exe
template=${coupled}/Data/VIC/templates/global/vic_global_5min_natural_template.txt
parameters=${project}/candidates/soil/vic_soil_soilgrids2_cosby_5m_image_driver_smoke_candidate_v4/vic_global_5min_soilgrids2_cosby_image_driver_smoke_candidate_v4.nc
run_root=${project}/diagnostics/soil/vic_image_smoke_candidate_v4/jobs/${SLURM_JOB_ID}
config=${run_root}/vic_image_soil_smoke_candidate_v4.txt
result_directory=${run_root}/results

cd "${project}"
mkdir -p logs/soil/vic_image_smoke_v4 "${run_root}" "${result_directory}"
test ! -e "${config}"
/home/WUR/liu297/miniconda3/envs/vic_global/bin/python tools/build_soil_vic_smoke_config.py \
  "${template}" "${parameters}" "${result_directory}" "${config}"
sha256sum "${config}" > "${config}.sha256"
grep -q '^INIT_STATE[[:space:]]\+FALSE$' "${config}"
if grep -Eq '^(STATENAME|STATEYEAR|STATEMONTH|STATEDAY|STATESEC|STATE_FORMAT)[[:space:]]' "${config}"; then
  echo "State-output keyword unexpectedly remains active in ${config}" >&2
  exit 1
fi

module purge
module load legacy
module load slurm shared
module load mpich/gcc/64/3.1.3
module load netcdf/gcc/64/4.6.1

mpirun -np "${SLURM_NTASKS}" "${vic_exe}" -g "${config}"
