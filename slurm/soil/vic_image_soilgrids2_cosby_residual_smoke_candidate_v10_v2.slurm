#!/usr/bin/env bash
#SBATCH --job-name=soil_smoke_v10v2
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --ntasks=16
#SBATCH --cpus-per-task=1
#SBATCH --mem=320G
#SBATCH --output=logs/soil/vic_image_smoke_v10_v2/%x_%j.out
#SBATCH --error=logs/soil/vic_image_smoke_v10_v2/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
coupled=/lustre/nobackup/WUR/ESG/liu297/vic_coupled
vic_source=${coupled}/VIC
vic_exe=${vic_source}/vic/drivers/image/vic_image.exe
template=${coupled}/Data/VIC/templates/global/vic_global_5min_natural_template.txt
parameters=${project}/candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc
run_root=${project}/diagnostics/soil/vic_image_smoke_candidate_v10_v2/jobs/${SLURM_JOB_ID}
config=${run_root}/vic_image_soil_smoke_candidate_v10_v2.txt
result_directory=${run_root}/results
result_checksums=${run_root}/result_files.sha256

cd "${project}"
mkdir -p logs/soil/vic_image_smoke_v10_v2 "${run_root}" "${result_directory}"
test -x "${vic_exe}"
test -s "${template}"
test -s "${parameters}"
test ! -e "${config}"
test ! -e "${result_checksums}"

/home/WUR/liu297/miniconda3/envs/vic_global/bin/python \
  tools/build_soil_vic_smoke_config_v10_v2.py \
  "${template}" "${parameters}" "${result_directory}" "${config}"
sha256sum "${config}" "${parameters}" "${vic_exe}" > "${config}.inputs.sha256"
grep -q '^INIT_STATE[[:space:]]\+FALSE$' "${config}"
grep -q '^BASEFLOW[[:space:]]\+NIJSSEN2001' "${config}"
grep -q '^GWM[[:space:]]\+TRUE' "${config}"
grep -q '^AGGFREQ[[:space:]]\+NDAYS[[:space:]]\+1$' "${config}"
grep -Fq "PARAMETERS              ${parameters}" "${config}"
if grep -Eq '^(SAVE_STATE|STATENAME|STATEYEAR|STATEMONTH|STATEDAY|STATESEC|STATE_FORMAT)[[:space:]]' "${config}"; then
  echo "State-output keyword unexpectedly remains active in ${config}" >&2
  exit 1
fi

module purge
module load legacy
module load slurm shared
module load mpich/gcc/64/3.1.3
module load netcdf/gcc/64/4.6.1
export OMP_NUM_THREADS=1

mpirun -np "${SLURM_NTASKS}" "${vic_exe}" -g "${config}"
find "${result_directory}" -maxdepth 1 -type f -size +0c -print0 \
  | sort -z | xargs -0 -r sha256sum > "${result_checksums}"
test -s "${result_checksums}"
touch "${run_root}/SMOKE_SUCCESS"
