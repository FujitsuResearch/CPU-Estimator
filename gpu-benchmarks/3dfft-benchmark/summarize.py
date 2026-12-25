#!/usr/bin/env python3
# summarize.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import argparse
import csv
import re
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description="Summarize cuFFTMp benchmark logs as CSV")
parser.add_argument("logs", nargs="+", type=Path, help="Result .log files")
args = parser.parse_args()
fields = [
    "job_id", "mode", "mpi_ranks", "dim", "nx", "ny", "nz", "warmup",
    "iters", "time_per_fft_sec", "local_cufft_time_per_fft_sec",
    "comm_overhead_est_sec", "comm_overhead_ratio_percent",
    "estimated_tflops", "single_pass_effective_GBps", "log",
]
records = []
for path in args.logs:
    match = re.fullmatch(r"(\d+)_(ib_only|nvl4_ib)_([23])d_(\d+)x(\d+)x(\d+)\.log", path.name)
    if not match:
        parser.error(f"unexpected log filename: {path}")
    job_id, mode, dim, nx, ny, nz = match.groups()
    values = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            parts = line.strip().split(",")
            if parts[0] in fields and len(parts) == 2:
                if parts[0] in values:
                    parser.error(f"duplicate {parts[0]} in {path}")
                values[parts[0]] = parts[1]
            elif parts[0] == "global_size" and len(parts) == 4:
                values["global_size"] = parts[1:]
    required = [
        "mpi_ranks", "dim", "warmup", "iters", "time_per_fft_sec",
        "local_cufft_time_per_fft_sec", "comm_overhead_est_sec",
        "comm_overhead_ratio_percent", "estimated_tflops",
        "single_pass_effective_GBps", "global_size",
    ]
    missing = [key for key in required if key not in values]
    if missing:
        parser.error(f"missing fields in {path}: {', '.join(missing)}")
    if values["dim"] != dim or values["global_size"] != [nx, ny, nz]:
        parser.error(f"filename does not match benchmark dimensions: {path}")
    values.update(job_id=job_id, mode=mode, nx=nx, ny=ny, nz=nz, log=str(path))
    records.append({field: values[field] for field in fields})

writer = csv.DictWriter(sys.stdout, fieldnames=fields, lineterminator="\n")
writer.writeheader()
writer.writerows(records)
