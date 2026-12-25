#!/usr/bin/env bash
# env.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

# Source after loading the CUDA 13 and HPC-X modules.
if [ -z "${MPI_HOME:-}" ] || [ ! -f "$MPI_HOME/include/mpi.h" ]; then
  echo "ERROR: set MPI_HOME to the Open MPI installation containing include/mpi.h" >&2
  return 1
fi
_release_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CUDAQ_VENV="${CUDAQ_VENV:-$_release_dir/.venv}"
if [ ! -f "$CUDAQ_VENV/bin/activate" ]; then
  echo "ERROR: CUDA-Q virtual environment not found: $CUDAQ_VENV" >&2
  return 1
fi
source "$CUDAQ_VENV/bin/activate"
export MPI_PATH="$MPI_HOME" OPAL_PREFIX="$MPI_HOME"
export OMPI_MCA_opal_cuda_support=true OMPI_MCA_btl='^openib'
export OMPI_MCA_coll_hcoll_enable=0
export PATH="$MPI_HOME/bin:$PATH"
_hpcx_root="$(dirname "$MPI_HOME")"
for _libdir in "$MPI_HOME/lib" "$MPI_HOME/lib64" "$_hpcx_root/ucx/lib" \
  "$_hpcx_root/ucc/lib" "$_hpcx_root/hcoll/lib" "$_hpcx_root/sharp/lib"; do
  if [ -d "$_libdir" ]; then
    export LD_LIBRARY_PATH="$_libdir${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  fi
done
_site="$(python3 -c 'import sysconfig; print(sysconfig.get_path("purelib"))')" || return 1
export CUDAQ_MPI_COMM_LIB="$_site/distributed_interfaces/libcudaq_distributed_interface_mpi.so"
if [ ! -f "$CUDAQ_MPI_COMM_LIB" ]; then
  echo "ERROR: CUDA-Q MPI plugin not found: $CUDAQ_MPI_COMM_LIB" >&2
  echo "Build it against MPI_HOME as described in README.md." >&2
  return 1
fi
unset _release_dir _hpcx_root _libdir _site
