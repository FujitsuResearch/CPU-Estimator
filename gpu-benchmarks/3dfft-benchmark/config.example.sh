#!/bin/bash
# config.example.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

# Copy to config.sh and adjust for your environment. Use absolute paths.
SDK_ROOT=${SDK_ROOT:-/opt/nvidia/hpc_sdk/Linux_aarch64/26.3}
CUDA_HOME=${CUDA_HOME:-"${SDK_ROOT}/cuda"}
CUFFTMP_INC=${CUFFTMP_INC:-"${SDK_ROOT}/math_libs/13.1/targets/sbsa-linux/include/cufftmp"}
CUFFTMP_LIB=${CUFFTMP_LIB:-"${SDK_ROOT}/math_libs/13.1/targets/sbsa-linux/lib"}
NVSHMEM_HOME=${NVSHMEM_HOME:-"${SDK_ROOT}/comm_libs/13.1/nvshmem"}
MPI_HOME=${MPI_HOME:-"${SDK_ROOT}/comm_libs/mpi"}
MPICXX=${MPICXX:-"${MPI_HOME}/bin/mpicxx"}

export SDK_ROOT CUDA_HOME CUFFTMP_INC CUFFTMP_LIB NVSHMEM_HOME MPI_HOME MPICXX
export PATH="${MPI_HOME}/bin:${SDK_ROOT}/compilers/bin:${CUDA_HOME}/bin:${PATH}"
export LD_LIBRARY_PATH="${MPI_HOME}/lib:${SDK_ROOT}/compilers/lib:${CUFFTMP_LIB}:${NVSHMEM_HOME}/lib:${CUDA_HOME}/lib64:${LD_LIBRARY_PATH:-}"
export OPAL_PREFIX="${MPI_HOME}"
export PMIX_MCA_gds=${PMIX_MCA_gds:-hash}
