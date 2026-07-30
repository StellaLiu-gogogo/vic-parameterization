#!/bin/bash
#SBATCH --job-name=qa_vic_route_smoke
#SBATCH --output=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/smoke/logs/qa_vic_route_smoke_%j.out
#SBATCH --error=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/work/routing/smoke/logs/qa_vic_route_smoke_%j.err
#SBATCH --time=01:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=32G
#SBATCH --qos=std

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
smoke_root="${project}/work/routing/smoke"

cd "$project"
conda run -n vic_global python tools/qa_vic_routing_smoke.py \
    --smoke-root "$smoke_root" \
    --output-json "${smoke_root}/routing_daily_smoke_comparison.json"
