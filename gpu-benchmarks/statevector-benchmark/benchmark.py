#!/usr/bin/env python3
# benchmark.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

"""CUDA-Q distributed state-vector strong-scaling benchmark."""

import argparse
import math
import sys
import time

import cudaq


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--nqubits", type=int, required=True)
    parser.add_argument("--bench", choices=["ghz", "layered"], default="ghz")
    parser.add_argument("--layers", type=int, default=1)
    parser.add_argument("--shots", type=int, default=1000)
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--fp64", action="store_true")
    args = parser.parse_args()
    if args.nqubits < 2 or args.layers < 1 or args.shots < 1 or args.reps < 1 or args.warmup < 0:
        parser.error("nqubits must be >= 2; layers, shots and reps >= 1; warmup >= 0")
    return args


args = parse_args()
cudaq.set_target("nvidia", option="mgpu,fp64" if args.fp64 else "mgpu")
cudaq.mpi.initialize()
rank = cudaq.mpi.rank()
nranks = cudaq.mpi.num_ranks()
n = args.nqubits

if nranks < 1 or nranks & (nranks - 1) != 0 or nranks > 2**n:
    if rank == 0:
        print("ERROR: ranks must be a power of two and not exceed 2**nqubits", file=sys.stderr)
    cudaq.mpi.finalize()
    sys.exit(1)


@cudaq.kernel
def ghz(n: int):
    q = cudaq.qvector(n)
    h(q[0])
    for i in range(1, n):
        x.ctrl(q[0], q[i])
    mz(q)


@cudaq.kernel
def layered(n: int, layers: int):
    q = cudaq.qvector(n)
    for _layer in range(layers):
        for i in range(n):
            h(q[i])
        for i in range(n - 1):
            x.ctrl(q[i], q[i + 1])
        x.ctrl(q[n - 1], q[0])
    mz(q)


def run_once():
    start = time.perf_counter()
    if args.bench == "ghz":
        cudaq.sample(ghz, n, shots_count=args.shots)
    else:
        cudaq.sample(layered, n, args.layers, shots_count=args.shots)
    return time.perf_counter() - start


for _ in range(args.warmup):
    run_once()
times = [run_once() for _ in range(args.reps)]

if rank == 0:
    bytes_per_amp = 16 if args.fp64 else 8
    global_qubits = int(math.log2(nranks))
    local_gb = 2 ** (n - global_qubits) * bytes_per_amp / 1e9
    precision = "fp64" if args.fp64 else "fp32"
    gates = n if args.bench == "ghz" else args.layers * (2 * n)
    print(f"# times(s): best={min(times):.4f} all={[round(t, 4) for t in times]}")
    print(f"RESULT,{args.bench},{n},{nranks},{precision},{args.layers},{gates},{min(times):.6f},{local_gb:.4f}")

cudaq.mpi.finalize()
