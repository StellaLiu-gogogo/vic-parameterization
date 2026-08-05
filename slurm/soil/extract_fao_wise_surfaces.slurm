#!/usr/bin/env bash
#SBATCH --job-name=fao_wise_extract
#SBATCH --time=00:30:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --output=logs/soil/fao_wise_extract_%j.out
#SBATCH --error=logs/soil/fao_wise_extract_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
archive=/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/vicsoil_global.tar.gz
destination="${project}/intermediate/soil/vic_soil_fao_wise_cosby_5m_v1/source_surfaces_v1"
manifest="${project}/manifests/soil/fao_wise_source_surfaces_v1.json"

cd "${project}"
mkdir -p logs/soil
test ! -e "${destination}"
test ! -e "${manifest}"
export PYTHONPATH="${project}/src:${project}"
conda run -n vic_global python -m vic_parameter.soil.cli extract-fao-wise-surfaces \
  "${archive}" "${destination}" --manifest "${manifest}"
