#!/bin/bash
#SBATCH --job-name=hdf-compress-test
#SBATCH --time=04:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=4
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/hdf_compression_benchmark_%j.out
#SBATCH --error=logs/hdf_compression_benchmark_%j.err

set -euo pipefail

source_root="cache/global_albedo_2003_2022/MCD43A3/2003"
output_dir="work/compression_benchmark/MCD43A3_2003_${SLURM_JOB_ID}"
sample_list="${output_dir}/sample_files.txt"
mkdir -p "${output_dir}"

# Deterministic, approximately uniform sample across the sorted year/tile/file list.
find "${source_root}" -type f -name '*.hdf' -print0 \
  | sort -z \
  | awk -v RS='\0' -v ORS='\0' '
      { paths[NR] = $0 }
      END {
        samples = 24
        for (i = 0; i < samples; i++) {
          idx = 1 + int(i * (NR - 1) / (samples - 1))
          print paths[idx]
        }
      }
    ' \
  | tr '\0' '\n' > "${sample_list}"

tar_path="${output_dir}/sample.tar"
gzip_path="${tar_path}.gz"
zstd_path="${tar_path}.zst"
xz_path="${tar_path}.xz"

tar -cf "${tar_path}" -T "${sample_list}"
gzip -6 -c "${tar_path}" > "${gzip_path}"
zstd -3 -T4 -q -c "${tar_path}" > "${zstd_path}"
xz -3 -T4 -c "${tar_path}" > "${xz_path}"

python - "${sample_list}" "${tar_path}" "${gzip_path}" "${zstd_path}" "${xz_path}" <<'PY'
import json
import os
import sys
from pathlib import Path

sample_list, tar_path, gzip_path, zstd_path, xz_path = map(Path, sys.argv[1:])
samples = [Path(line) for line in sample_list.read_text().splitlines() if line]
raw_bytes = sum(path.stat().st_size for path in samples)
archives = {
    "tar": tar_path,
    "tar_gzip_6": gzip_path,
    "tar_zstd_3": zstd_path,
    "tar_xz_3": xz_path,
}
payload = {
    "sample_count": len(samples),
    "sample_raw_bytes": raw_bytes,
    "sample_files": [str(path) for path in samples],
    "archives": {
        name: {
            "path": str(path),
            "bytes": path.stat().st_size,
            "ratio_to_raw": path.stat().st_size / raw_bytes,
            "space_saving_fraction": 1.0 - path.stat().st_size / raw_bytes,
        }
        for name, path in archives.items()
    },
}
report = tar_path.parent / "compression_benchmark.json"
temporary = report.with_suffix(".json.tmp")
temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
os.replace(temporary, report)
print(json.dumps(payload, indent=2, sort_keys=True))
PY
