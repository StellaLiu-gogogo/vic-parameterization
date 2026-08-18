#!/bin/bash
#SBATCH --job-name=wu-country
#SBATCH --time=03:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_country_%j.out
#SBATCH --error=logs/wateruse_country_%j.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
conda run --no-capture-output -n vic_global python -u tools/build_wateruse_country_fractions.py
