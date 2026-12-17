# CPU-Estimator

CPU-Estimator provides functionalities for CPU performance analysis and estimation. It features a Performance Information Collection Tool that collects performance profile data using Linux Perf. The Performance Estimation Tool then uses the collected profile data and Amdahl’s law to predict CPU execution times for different core counts.

For the Japanese documentation, see [docs/how_to_use.md](docs/how_to_use.md).

## Performance Information Collection Tool

### Overview

The collection tool measures performance information for a specified executable, including execution time and hardware event counts. For perf collection, it targets the main thread of the process being measured, not all threads independently. For MPI, it targets the process treated as rank 0.

### Requirements

The tool has been tested in the following environment:

- **Machine:** NVIDIA Grace Hopper Superchip (GH200)
- **OS:** Ubuntu 24.04.4 LTS
- **Commands and packages:** `perf` (`linux-tools-common`), `lscpu` and `setsid` (`util-linux`), `uuidgen` (`uuid-runtime`), and standard shell commands such as `awk`, `grep`, `sed`, `sort`, `head`, `rm`, `tee`, `date`, `basename`, `dirname`, and `readlink`
- **Python:** 3.8 or later; only the standard library is used
- **MPI implementation:** Open MPI

### Files

```text
collect/
|-- performance_collect.sh
|-- mpi_performance_collect.sh -> performance_collect.sh (symbolic link)
|-- perf_common.sh
|-- enviroment_set.sh
|-- run_appli.sh
|-- mem_band_check.sh
|-- run_perf.sh
|-- run_wrapper.sh
`-- perf_aggregate.py
```

### Configuration

The tool uses `perf` to measure hardware events. You can select the events to measure and, optionally, measure only a specified region of the application.

#### Hardware events

Edit the `RECORD_EVENTS` array in `collect/enviroment_set.sh`. `cycles` is required to calculate execution time; additional events may be added as space-separated entries. Use `perf list` to see the events supported by the system.

For example:

```bash
RECORD_EVENTS=("cycles" "instructions" "branches" "cache-misses")
```

Depending on the number of events, the tool may run `perf` multiple times, since the number of events that can be collected in one run is limited.

#### Region measurement

To measure a specific region rather than the entire application, set `CE_REGION_MODE=TRUE` and insert the provided control functions or subroutines into the application. The feature uses perf's FIFO control interface to start and stop measurement. See [Region measurement](#appendix-region-measurement) for implementation and build instructions.

### Usage

Choose one of the following scripts according to the program type. The executable or script passed to either command must have execute permission (`chmod +x`).

#### Non-MPI programs

To run a binary directly:

```bash
./collect/performance_collect.sh <executable>
```

If a wrapper script runs the binary to be measured, specify the binary path exactly as it appears in the script using `BINARY_NAME`:

```bash
BINARY_NAME=./a.out ./collect/performance_collect.sh <wrapper-script>
```

#### MPI programs

```bash
BINARY_NAME=./mpi.out ./collect/mpi_performance_collect.sh <command>
```

The tool obtains the following from the environment of the process it treats as MPI rank 0:

- Total MPI processes: `OMPI_COMM_WORLD_SIZE` or `PMI_SIZE`
- Processes per node: `OMPI_COMM_WORLD_LOCAL_SIZE` or `MPI_LOCALNRANKS`
- Threads per process: `OMP_NUM_THREADS`, or 1 if it cannot be obtained

The generated JSON records these values in `mpi_exec_config` and `mpi_rank_info`, for example:

```json
{
  "SamplingFrequency": 100,
  "cores": 288,
  "mpi_exec_config": {
    "nodes": 2,
    "procs": 32,
    "threads_per_proc": 9
  },
  "mpi_rank_info": {
    "host_name": "node001",
    "mpi_rank_id": 0
  },
  "function_info": { "...": [] }
}
```

Notes:

- Scripts must start with a shebang such as `#!/bin/bash`.
- MPI measurements may not have the same accuracy as non-MPI measurements; a warning is emitted.
- With uneven process placement, the node count in the JSON and its filename may be incorrect.
- Run the collection tool on the same node as MPI rank 0. The tool treats the target process with the smallest PID as rank 0; if that is not the actual rank 0, another rank is measured and recorded as rank 0. Avoid running other jobs with the same binary name concurrently.
- During perf collection, the application runs in a separate session without a controlling terminal. If `perf record` fails, the tool terminates its local process group. Termination of MPI processes on other nodes depends on the MPI launcher; check the job status if necessary.
- Specify a single positive integer for `OMP_NUM_THREADS`; comma-separated lists such as `2,1` are not supported. For non-MPI programs with `CE_AUTO_MODE` disabled, it must be set and nonempty.
- For MPI, an unset `OMP_NUM_THREADS` is recorded as one thread per process. For MPI with OpenMP, set it explicitly to a positive integer. If `num_threads`, `omp_set_num_threads()`, or similar mechanisms cause the actual thread count to differ, the recorded core count and estimates may be inaccurate.

### Collection environment variables

All settings below are optional unless stated otherwise.

| Variable | Description | Default |
|---|---|---|
| `KEEP_TMP` | Keep performance-related temporary files in the current directory when `TRUE`; delete them when `FALSE`. | `FALSE` |
| `RUN_ASIS_AGAIN` | In non-MPI auto mode, rerun the uninstrumented executable after reducing the thread count when a memory bandwidth bottleneck is detected. | `TRUE` |
| `BINARY_NAME` | Required for MPI and for measuring a binary launched by a wrapper script. Specify the binary path exactly as written in the script or MPI launch command, whether relative or absolute. | Unset |
| `OMP_NUM_THREADS` | Required in non-MPI manual mode; specify the number of threads as a positive integer. For MPI, one thread is recorded if the value cannot be obtained. In non-MPI auto mode, the tool sets it automatically. | Unset |
| `SAMPLING_FREQ` | `perf record` sampling frequency, in samples per second. | `100` |
| `THRESHOLD_SECONDS` | Application runtime threshold in integer seconds; runs measured in integer seconds at or below this value are rejected. | `5` |
| `THRESHOLD_BW_RATIO` | Memory bandwidth bottleneck threshold as a ratio of the Grace specification. | `0.70` |
| `MBW_WARN_AS_ERR` | For MPI or non-MPI manual mode, treat a detected memory bandwidth bottleneck as an error when `TRUE`; otherwise issue a warning. | `FALSE` |
| `SYSTEM_NAME` | Set to `GH200` to check memory bandwidth. Other values skip the check with a warning. | `GENERIC` |
| `CE_AUTO_MODE` | For non-MPI programs, when `TRUE`, automatically set `OMP_NUM_THREADS` to the machine's physical core count, then to half the selected count. If a memory bandwidth bottleneck is detected, halve the count and repeat the check; the tool exits with an error if the count reaches zero. This setting does not enable automatic adjustment for MPI. | `FALSE` |
| `CE_REGION_MODE` | Enable region measurement when `TRUE`. | `FALSE` |
| `CE_PERF_CTL_FILE` | Path to the perf control named pipe (FIFO). If unset, the tool uses `perf_ctl` in the current directory. If the path already exists, the tool exits with an error without removing it. | Unset |

### Collection examples

```bash
# Direct execution with 72 threads
export OMP_NUM_THREADS=72
./collect/performance_collect.sh ./stream_c.exe

# Set the sampling frequency
SAMPLING_FREQ=200 ./collect/performance_collect.sh ./stream_c.exe

# Measure a binary launched by a wrapper script
BINARY_NAME=/path/to/stream_c.exe ./collect/performance_collect.sh ./run.sh

# Enable the GH200 memory bandwidth check
SYSTEM_NAME=GH200 ./collect/performance_collect.sh ./stream_c.exe

# Measure a specified region
CE_REGION_MODE=TRUE ./collect/performance_collect.sh ./stream_c.exe

# Automatically select the thread counts for two measurements
CE_AUTO_MODE=TRUE ./collect/performance_collect.sh ./stream_c.exe
```

For the wrapper example, `run.sh` could contain:

```bash
#!/bin/bash
/path/to/stream_c.exe
```

For non-MPI programs, with `CE_AUTO_MODE=FALSE`, one JSON file is created in the current directory. With `CE_AUTO_MODE=TRUE`, two are created: one using the selected thread count and one using half as many (rounded down). The selected count starts at the machine's physical core count and may be reduced by the memory bandwidth check. Their names follow:

```text
<executable>_NOMPI_T<threads>_<YYYYmmddHHMMSS>_<UUID>.json
```

An MPI job script example:

```bash
#!/bin/bash
#SBATCH --job-name=mpi_test
#SBATCH --nodes=1
#SBATCH --ntasks=4
#SBATCH --ntasks-per-node=4
#SBATCH --cpus-per-task=18
#SBATCH --output=result_%j.out
#SBATCH --error=result_%j.err
#SBATCH --partition=xxx

source MPI_SETTING.sh
export OMP_NUM_THREADS=18
export BINARY_NAME=./stream_mpi.exe
./collect/mpi_performance_collect.sh mpirun -n 4 ${BINARY_NAME}
```

Submit it with `sbatch run.sh`. One JSON file is created in the current directory:

```text
<executable>_MPI_N<nodes>_P<procs>_T<threads>_<YYYYmmddHHMMSS>_<UUID>.json
```

Here, `nodes` is the number of nodes, `procs` is the total number of MPI processes, and `threads` is the number of threads per process.

## Performance Estimation Tool

### Overview and requirements

The estimation tool analyzes two collected JSON files and applies Amdahl's law to estimate execution time. It has been tested on Linux (Ubuntu 24.04.3 LTS) with Python 3.8 or later. It uses only Python's standard library.

```text
estimate/
|-- performance_estimate.py
|-- perf_analysis.py
|-- perf_estimate.py
`-- perf_estimate_common.py
```

### Usage

```bash
python3 ./estimate/performance_estimate.py <input1.json> <input2.json> -e <estimated-cores>
```

The input files must describe measurements of the same program, on the same CPU architecture, using the same parallel execution model (MPI or non-MPI). The tool does not strictly validate these conditions: mixing MPI and non-MPI inputs, different programs, or different architectures may produce meaningless or inaccurate estimates without an error.

### Estimation options

| Argument | Required | Description | Default |
|---|---|---|---|
| Two JSON files | Yes | Collection results, in either order. | — |
| `-e` | Yes | Target core count as a positive integer. | — |
| `-l` | No | Maximum number of functions in the text output, as a positive integer. | No limit |
| `-o` | No | Output JSON filename. | `estimate_<YYYYmmddHHMMSS>_<UUID>.json` |
| `-t` | No | Output text filename. | `estimate_<YYYYmmddHHMMSS>_<UUID>.txt` |
| `-v` | No | Print calculation details to standard output. | Disabled |
| `--split-table`, `--no-split-table` | No | Display times and event values in separate tables, or side by side. | `--split-table` |
| `--demangle`, `--no-demangle` | No | Enable or disable demangling of C++ function names. | `--demangle` |

### Estimation examples and output

```bash
python3 ./estimate/performance_estimate.py input1.json input2.json -e 144
python3 ./estimate/performance_estimate.py input1.json input2.json -e 144 -l 5 -o estimate.json
```

The tool writes JSON and text output using the default names above or the names passed with `-o` and `-t`. Functions are based on the input with the higher core count. If a calculated parallelization rate is outside `[0, 1]`, it is adjusted to that range: the text output marks the function with `*` in the `Adjusted` column, the JSON sets `Adjusted` to `true`, and a warning is emitted.

Example text output (abbreviated):

```text
                    |                    Measurement                    |        Estimated        | Adjusted |
--------------------------------------------------------------------------------------------------------------
                    |    36 core time(sec)    |    72 core time(sec)    |   144 core time(sec)    |          |
(ApplicationTotal)  |                    9.80 |                    9.54 |                    8.49 |          |
main._omp_fn.4      |                    8.35 |                    6.31 |                    5.29 |          |
_raw_spin_unlock_irq|                    0.01 |                    0.26 |                    0.26 |    *     |

                    |  72 core event                                                                    |
                    |------------------------------------------------------------------------------------
                    |       cycles       |    instructions    |      branches      |    cache-misses    |
(ApplicationTotal)  |        27632359363 |         6009970556 |         1210102950 |          310729311 |
main._omp_fn.4      |        27269317150 |         4877203370 |          946885213 |          310318150 |
_raw_spin_unlock_irq|           99029150 |             242780 |               4863 |             377606 |
```

Example warning:

```text
[WARNING] Some calculated parallelization rates (P) were adjusted to fit within the [0, 1] range. For details on these adjustments, please run the tool with the '-v' option.
```

## Troubleshooting

### Collection tool

#### Missing commands

If a command is not found, install its package and ensure the command is on `PATH`:

| Error | Package |
|---|---|
| `perf: command not found` | `linux-tools-common` |
| `numactl: command not found` | `numactl` |
| `lscpu: command not found` | `util-linux` |
| `uuidgen: command not found` | `uuid-runtime` |

#### Application runtime at or below the threshold

```text
[ERROR] performance collect terminated.
[ERROR] because, ApplicationTime less than 5(sec)
```

The uninstrumented runtime measured by `run_appli.sh` in integer seconds is at or below the default five-second threshold; short runs may produce unreliable measurements. Increase the workload or change `THRESHOLD_SECONDS`, for example `export THRESHOLD_SECONDS=1`.

#### Binary name undefined or not found

```text
[ERROR] BINARY_NAME not define.
# or
[ERROR] "BINARY_NAME=./main" not found
[ERROR] Please check again
```

Set `BINARY_NAME` to the exact binary path used by the wrapper or `mpirun`, for example `export BINARY_NAME='[actual binary name]'`. Check that it appears in `ps -u "$(id -un)" -Lf`.

#### Memory bandwidth bottleneck

Example warning:

```text
[WARNING] The measured pattern is memory-bandwidth-bound. Please interpret the results with caution.
```

Example error when `MBW_WARN_AS_ERR=TRUE`:

```text
[ERROR] Environment variable MBW_WARN_AS_ERR is set, and the measurement indicates that the workload is memory-bandwidth-bound.
[ERROR] Please reduce the number of threads to avoid the memory bandwidth bottleneck.
[ERROR] Execution will be terminated.
```

`mem_band_check.sh` detected bandwidth at or above the threshold relative to the theoretical bandwidth (default `0.70`). Consider the bottleneck when interpreting results. To reduce bandwidth load, reduce the thread count; adjust `THRESHOLD_BW_RATIO` if appropriate. In MPI or non-MPI manual mode, set `MBW_WARN_AS_ERR=FALSE` to continue with a warning rather than an error. In non-MPI auto mode, the tool reduces the thread count and repeats the check.

#### Region control file errors

If the control file is not set or cannot be opened:

```text
[ERROR] CE_PERF_CTL_FILE is not set. Please set CE_PERF_CTL_FILE to the path of the control file before running this tool.
# or
[ERROR] Failed to open perf control file '[FILE_PATH]': [err_str]
```

With `CE_REGION_MODE=TRUE`, check `CE_PERF_CTL_FILE` and write permissions for the specified path.

If the functions are called out of order:

```text
[ERROR] ce_perf_ctl_enable called before ce_perf_ctl_init.
# or
[ERROR] ce_perf_ctl_disable called before ce_perf_ctl_init.
```

Call `ce_perf_ctl_init` near the start of the application before either function.

If writing to the control file fails:

```text
[ERROR] Failed to write "enable" to control file: [err_str]
# or
[ERROR] Failed to write "disable" to control file: [err_str]
```

Check disk space and filesystem status.

#### MPI environment variables unavailable

```text
[ERROR] failed to obtain environment variables (OMPI_COMM_WORLD_SIZE, PMI_SIZE) from MPI rank 0.
# or
[ERROR] failed to obtain environment variables (OMPI_COMM_WORLD_LOCAL_SIZE, MPI_LOCALNRANKS) from MPI rank 0.
```

The tool could not obtain the process count or local process count from the process treated as rank 0. Check that the MPI environment provides Open MPI or MPICH (Intel MPI).

### Estimation tool

- **`python3: command not found`:** Install Python 3.8 or later and ensure it is on `PATH`.
- **C++ names remain mangled:** Install `binutils` and ensure `c++filt` is on `PATH`. If unavailable, the original names are used without an error message.
- **The two input core counts are the same:** Select JSON files measured with different core counts:

  ```text
  [ERROR] The two input files have the same number of cores.
  [ERROR] Check the JSON files.
  ```

## Appendix: Region measurement

### Procedure

1. Insert `ce_perf_ctl_init()` near application startup, `ce_perf_ctl_enable()` immediately before the region, `ce_perf_ctl_disable()` immediately after it, and `ce_perf_ctl_finalize()` before application exit.
2. Build the library and link it into the application.
3. Run the collection tool with `CE_REGION_MODE=TRUE`.

**Important:** In region mode, if the path specified by `CE_PERF_CTL_FILE` already exists, the tool exits with an error without removing it. Choose a path that does not exist. If unset, the path is `perf_ctl` in the current directory.

### Instrumenting Fortran

Import `ce_region_measurement_mod`. For a non-MPI program:

```fortran
program sample
  use ce_region_measurement_mod
  implicit none
  integer, parameter :: N = 100
  integer :: i

  call ce_perf_ctl_init()
  call ce_perf_ctl_enable()
  do i = 1, N
    ! Work to measure
  end do
  call ce_perf_ctl_disable()
  call ce_perf_ctl_finalize()
end program sample
```

For MPI, call all four functions only on rank 0, after `MPI_INIT` and before `MPI_FINALIZE`:

```fortran
program sample
  use mpi
  use ce_region_measurement_mod
  implicit none
  integer, parameter :: N = 100
  integer :: i, myrank, ierr

  call MPI_INIT(ierr)
  call MPI_COMM_RANK(MPI_COMM_WORLD, myrank, ierr)
  if (myrank == 0) call ce_perf_ctl_init()
  if (myrank == 0) call ce_perf_ctl_enable()
  do i = 1, N
    ! Work to measure
  end do
  if (myrank == 0) call ce_perf_ctl_disable()
  if (myrank == 0) call ce_perf_ctl_finalize()
  call MPI_FINALIZE(ierr)
end program sample
```

### Instrumenting C or C++

The following code examples are excerpts and require the surrounding application to compile.

Include `ce_region_measurement.h`. For a non-MPI program:

```c
#include "ce_region_measurement.h"
/* ... */
void sample() {
    ce_perf_ctl_init();
    ce_perf_ctl_enable();
    for (int i = 0; i < N; i++) {
        /* Work to measure */
    }
    ce_perf_ctl_disable();
    ce_perf_ctl_finalize();
}
```

For MPI, call all four functions only on rank 0, after `MPI_Init` and before `MPI_Finalize`:

```c
#include <mpi.h>
#include "ce_region_measurement.h"
/* ... */
int main(int argc, char **argv) {
    int myrank;
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &myrank);
    if (myrank == 0) ce_perf_ctl_init();
    if (myrank == 0) ce_perf_ctl_enable();
    for (int i = 0; i < N; i++) {
        /* Work to measure */
    }
    if (myrank == 0) ce_perf_ctl_disable();
    if (myrank == 0) ce_perf_ctl_finalize();
    MPI_Finalize();
    return 0;
}
```

### Building and running

Build the static library with GCC using the provided Makefile, adjusted for your environment if necessary:

```bash
make
```

This creates `build/lib/libce_region_measurement.a` and object files in `build/obj/`. Install the library and headers to a chosen directory:

```bash
export INSTALL_PATH=/path/to/install
make install prefix=${INSTALL_PATH}
```

This creates `lib/` and `include/` under the specified prefix. Without a prefix, the default is `~/local/`.

For C/C++, specify the header directory with `-I` and the library directory with `-L`:

```bash
gcc -I${INSTALL_PATH}/include -o app main.c -L${INSTALL_PATH}/lib -lce_region_measurement
```

For Fortran, first compile the supplied wrapper to create the `.mod` and `.o` files in the current directory, then compile and link the application:

```bash
gfortran -c ${INSTALL_PATH}/include/ce_region_measurement.f90
gfortran -I. -o app main.f90 -L${INSTALL_PATH}/lib -lce_region_measurement
```

Finally, run the instrumented binary with region mode enabled:

```bash
CE_REGION_MODE=TRUE ./collect/performance_collect.sh <built-binary>
```

## License

This project is licensed under the Apache License, Version 2.0.
See the [LICENSE](LICENSE) file for details.
