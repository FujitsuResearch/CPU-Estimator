#!/bin/bash
# build.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
CONFIG_FILE=${CONFIG_FILE:-"${ROOT}/config.sh"}
if [[ ! -f "${CONFIG_FILE}" ]]; then
    echo "ERROR: configuration not found: ${CONFIG_FILE}" >&2
    exit 1
fi
source "${CONFIG_FILE}"
for file in "${MPICXX}" "${CUDA_HOME}/include/cuda_runtime.h" "${CUFFTMP_INC}/cufftMp.h" "${NVSHMEM_HOME}/include/nvshmem.h"; do
    if [[ ! -f "${file}" ]]; then
        echo "ERROR: required file not found: ${file}" >&2
        exit 1
    fi
done
mkdir -p "${ROOT}/build"
"${MPICXX}" -std=c++17 -O3 \
    -I"${CUDA_HOME}/include" -I"${CUFFTMP_INC}" -I"${NVSHMEM_HOME}/include" \
    "${ROOT}/src/cufftmp_bench.cpp" \
    -L"${CUFFTMP_LIB}" -L"${CUDA_HOME}/lib64" -L"${NVSHMEM_HOME}/lib" -L"${MPI_HOME}/lib" \
    -lcufftMp -lcufft -lcudart -lnvshmem_host -lnvshmem_device -ldl -lrt -lpthread \
    -Wl,-rpath,"${CUFFTMP_LIB}" -Wl,-rpath,"${CUDA_HOME}/lib64" \
    -Wl,-rpath,"${NVSHMEM_HOME}/lib" -Wl,-rpath,"${MPI_HOME}/lib" \
    -o "${ROOT}/build/cufftmp_bench"
echo "Built: ${ROOT}/build/cufftmp_bench"
