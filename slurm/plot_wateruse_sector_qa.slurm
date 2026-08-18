#!/bin/bash
#SBATCH --job-name=wu-qa-fig
#SBATCH --time=03:00:00
#SBATCH --mem=48G
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_qa_fig_%j.out
#SBATCH --error=logs/wateruse_qa_fig_%j.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
conda run --no-capture-output -n vic_global python -u tools/plot_wateruse_sector_qa.py
