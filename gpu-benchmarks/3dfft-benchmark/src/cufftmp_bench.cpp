/* cufftmp_bench.cpp COPYRIGHT FUJITSU LIMITED 2026 */
/* SPDX-License-Identifier: Apache-2.0 */

#include <mpi.h>
#include <cuda_runtime.h>
#include <cufft.h>
#include <cufftMp.h>

#include <cstdio>
#include <cstdlib>
#include <complex>
#include <vector>
#include <string>
#include <algorithm>
#include <cmath>
#include <climits>

#define CHECK_MPI(call)                                                       \
    do {                                                                      \
        int _err = (call);                                                    \
        if (_err != MPI_SUCCESS) {                                            \
            fprintf(stderr, "MPI error at %s:%d\n", __FILE__, __LINE__);      \
            MPI_Abort(MPI_COMM_WORLD, _err);                                  \
        }                                                                     \
    } while (0)

#define CHECK_CUDA(call)                                                      \
    do {                                                                      \
        cudaError_t _err = (call);                                            \
        if (_err != cudaSuccess) {                                            \
            fprintf(stderr, "CUDA error at %s:%d: %s\n",                     \
                    __FILE__, __LINE__, cudaGetErrorString(_err));            \
            MPI_Abort(MPI_COMM_WORLD, 1);                                     \
        }                                                                     \
    } while (0)

#define CHECK_CUFFT(call)                                                     \
    do {                                                                      \
        cufftResult _err = (call);                                            \
        if (_err != CUFFT_SUCCESS) {                                          \
            fprintf(stderr, "cuFFT/cuFFTMp error at %s:%d: code=%d\n",        \
                    __FILE__, __LINE__, (int)_err);                           \
            MPI_Abort(MPI_COMM_WORLD, 1);                                     \
        }                                                                     \
    } while (0)

static long long get_arg_ll(int argc, char** argv, const char* key, long long defval) {
    for (int i = 1; i < argc - 1; i++) {
        if (std::string(argv[i]) == key) return std::atoll(argv[i + 1]);
    }
    return defval;
}

static int get_arg_int(int argc, char** argv, const char* key, int defval) {
    return static_cast<int>(get_arg_ll(argc, argv, key, defval));
}

static bool has_flag(int argc, char** argv, const char* key) {
    for (int i = 1; i < argc; i++) {
        if (std::string(argv[i]) == key) return true;
    }
    return false;
}

static void reduce_time_stats(double local_elapsed,
                              MPI_Comm comm,
                              double* max_elapsed,
                              double* min_elapsed,
                              double* avg_elapsed) {
    int nranks = 1;
    CHECK_MPI(MPI_Comm_size(comm, &nranks));

    double sum_elapsed = 0.0;
    CHECK_MPI(MPI_Reduce(&local_elapsed, max_elapsed, 1, MPI_DOUBLE, MPI_MAX, 0, comm));
    CHECK_MPI(MPI_Reduce(&local_elapsed, min_elapsed, 1, MPI_DOUBLE, MPI_MIN, 0, comm));
    CHECK_MPI(MPI_Reduce(&local_elapsed, &sum_elapsed, 1, MPI_DOUBLE, MPI_SUM, 0, comm));

    *avg_elapsed = sum_elapsed / static_cast<double>(nranks);
}

int main(int argc, char** argv) {
    CHECK_MPI(MPI_Init(&argc, &argv));

    MPI_Comm comm = MPI_COMM_WORLD;

    int rank = 0;
    int nranks = 1;
    CHECK_MPI(MPI_Comm_rank(comm, &rank));
    CHECK_MPI(MPI_Comm_size(comm, &nranks));

    const int dim = get_arg_int(argc, argv, "--dim", 3);
    const long long nx = get_arg_ll(argc, argv, "--nx", 256);
    const long long ny = get_arg_ll(argc, argv, "--ny", nx);
    const long long nz_in = get_arg_ll(argc, argv, "--nz", nx);
    const long long nz = (dim == 2) ? 1 : nz_in;

    const int warmup = get_arg_int(argc, argv, "--warmup", 3);
    const int iters  = get_arg_int(argc, argv, "--iters", 10);
    const bool check = has_flag(argc, argv, "--check");

    if (!(dim == 2 || dim == 3)) {
        if (rank == 0) {
            fprintf(stderr, "ERROR: --dim must be 2 or 3. dim=%d\n", dim);
        }
        MPI_Abort(comm, 1);
    }

    if (nx <= 0 || ny <= 0 || nz <= 0 || nx > INT_MAX || ny > INT_MAX ||
        nz > INT_MAX || warmup < 0 || iters <= 0) {
        if (rank == 0) {
            fprintf(stderr, "ERROR: dimensions must be positive int values, warmup >= 0 and iters > 0\n");
        }
        MPI_Abort(comm, 1);
    }

    if (nx % nranks != 0) {
        if (rank == 0) {
            fprintf(stderr, "ERROR: nx must be divisible by MPI ranks. nx=%lld ranks=%d\n", nx, nranks);
        }
        MPI_Abort(comm, 1);
    }

    int ndev = 0;
    CHECK_CUDA(cudaGetDeviceCount(&ndev));
    if (ndev <= 0) {
        fprintf(stderr, "No CUDA device found\n");
        MPI_Abort(comm, 1);
    }

    MPI_Comm local_comm;
    CHECK_MPI(MPI_Comm_split_type(comm, MPI_COMM_TYPE_SHARED, rank, MPI_INFO_NULL, &local_comm));
    int local_rank = 0;
    CHECK_MPI(MPI_Comm_rank(local_comm, &local_rank));
    CHECK_MPI(MPI_Comm_free(&local_comm));
    CHECK_CUDA(cudaSetDevice(ndev == 1 ? 0 : local_rank % ndev));

    int dev = 0;
    CHECK_CUDA(cudaGetDevice(&dev));

    char host[MPI_MAX_PROCESSOR_NAME];
    int hostlen = 0;
    CHECK_MPI(MPI_Get_processor_name(host, &hostlen));

    const long long local_nx = nx / nranks;

    const size_t local_elems =
        static_cast<size_t>(local_nx) *
        static_cast<size_t>(ny) *
        static_cast<size_t>(nz);

    std::vector<std::complex<float>> h_data(local_elems);
    std::fill(h_data.begin(), h_data.end(), std::complex<float>(1.0f, 0.0f));

    if (rank == 0) {
        printf("benchmark,cufftmp_c2c_single_with_local_cufft_estimate\n");
        printf("dim,%d\n", dim);
        printf("global_size,%lld,%lld,%lld\n", nx, ny, nz);
        printf("local_size,%lld,%lld,%lld\n", local_nx, ny, nz);
        printf("mpi_ranks,%d\n", nranks);
        printf("warmup,%d\n", warmup);
        printf("iters,%d\n", iters);
        fflush(stdout);
    }

    printf("rank_info,rank=%d,host=%s,device=%d,visible_devices=%d\n", rank, host, dev, ndev);
    fflush(stdout);

    CHECK_MPI(MPI_Barrier(comm));

    // ============================================================
    // 1. Local cuFFT benchmark
    // ============================================================

    cufftComplex* d_local = nullptr;
    cufftHandle local_plan = 0;

    double local_plan_time_sec = 0.0;
    double local_alloc_time_sec = 0.0;
    double local_cufft_elapsed = 0.0;
    double local_cufft_max = 0.0;
    double local_cufft_min = 0.0;
    double local_cufft_avg_rank = 0.0;

    {
        double t0 = MPI_Wtime();

        CHECK_CUDA(cudaMalloc(reinterpret_cast<void**>(&d_local),
                              local_elems * sizeof(cufftComplex)));

        CHECK_CUDA(cudaMemcpy(d_local,
                              h_data.data(),
                              local_elems * sizeof(cufftComplex),
                              cudaMemcpyHostToDevice));
        CHECK_CUDA(cudaDeviceSynchronize());

        double t1 = MPI_Wtime();
        local_alloc_time_sec = t1 - t0;

        double tp0 = MPI_Wtime();

        if (dim == 2) {
            CHECK_CUFFT(cufftPlan2d(&local_plan,
                                    static_cast<int>(local_nx),
                                    static_cast<int>(ny),
                                    CUFFT_C2C));
        } else {
            CHECK_CUFFT(cufftPlan3d(&local_plan,
                                    static_cast<int>(local_nx),
                                    static_cast<int>(ny),
                                    static_cast<int>(nz),
                                    CUFFT_C2C));
        }

        double tp1 = MPI_Wtime();
        local_plan_time_sec = tp1 - tp0;

        for (int i = 0; i < warmup; i++) {
            CHECK_CUFFT(cufftExecC2C(local_plan, d_local, d_local, CUFFT_FORWARD));
        }

        CHECK_CUDA(cudaDeviceSynchronize());
        CHECK_MPI(MPI_Barrier(comm));

        double tr0 = MPI_Wtime();

        for (int i = 0; i < iters; i++) {
            CHECK_CUFFT(cufftExecC2C(local_plan, d_local, d_local, CUFFT_FORWARD));
        }

        CHECK_CUDA(cudaDeviceSynchronize());
        double tr1 = MPI_Wtime();

        local_cufft_elapsed = tr1 - tr0;

        reduce_time_stats(local_cufft_elapsed,
                          comm,
                          &local_cufft_max,
                          &local_cufft_min,
                          &local_cufft_avg_rank);

        CHECK_CUFFT(cufftDestroy(local_plan));
        CHECK_CUDA(cudaFree(d_local));
    }

    CHECK_MPI(MPI_Barrier(comm));

    // ============================================================
    // 2. Distributed cuFFTMp benchmark
    // ============================================================

    cufftHandle plan = 0;
    size_t workspace = 0;

    double dist_plan_time_sec = 0.0;
    double dist_alloc_h2d_time_sec = 0.0;
    double dist_elapsed = 0.0;
    double dist_max = 0.0;
    double dist_min = 0.0;
    double dist_avg_rank = 0.0;

    cudaLibXtDesc* desc = nullptr;

    {
        double tp0 = MPI_Wtime();

        CHECK_CUFFT(cufftCreate(&plan));

        if (dim == 2) {
            CHECK_CUFFT(cufftMpMakePlan2d(
                plan,
                static_cast<size_t>(nx),
                static_cast<size_t>(ny),
                CUFFT_C2C,
                &comm,
                CUFFT_COMM_MPI,
                &workspace
            ));
        } else {
            CHECK_CUFFT(cufftMpMakePlan3d(
                plan,
                static_cast<size_t>(nx),
                static_cast<size_t>(ny),
                static_cast<size_t>(nz),
                CUFFT_C2C,
                &comm,
                CUFFT_COMM_MPI,
                &workspace
            ));
        }

        double tp1 = MPI_Wtime();
        dist_plan_time_sec = tp1 - tp0;

        double ta0 = MPI_Wtime();

        CHECK_CUFFT(cufftXtMalloc(plan, &desc, CUFFT_XT_FORMAT_INPLACE));
        CHECK_CUFFT(cufftXtMemcpy(plan, desc, h_data.data(), CUFFT_COPY_HOST_TO_DEVICE));
        CHECK_CUDA(cudaDeviceSynchronize());

        double ta1 = MPI_Wtime();
        dist_alloc_h2d_time_sec = ta1 - ta0;

        for (int i = 0; i < warmup; i++) {
            CHECK_CUFFT(cufftXtExecDescriptor(plan, desc, desc, CUFFT_FORWARD));
        }

        CHECK_CUDA(cudaDeviceSynchronize());
        CHECK_MPI(MPI_Barrier(comm));

        double tr0 = MPI_Wtime();

        for (int i = 0; i < iters; i++) {
            CHECK_CUFFT(cufftXtExecDescriptor(plan, desc, desc, CUFFT_FORWARD));
        }

        CHECK_CUDA(cudaDeviceSynchronize());
        double tr1 = MPI_Wtime();

        dist_elapsed = tr1 - tr0;

        reduce_time_stats(dist_elapsed,
                          comm,
                          &dist_max,
                          &dist_min,
                          &dist_avg_rank);

        if (check) {
            CHECK_CUFFT(cufftXtMemcpy(plan, h_data.data(), desc, CUFFT_COPY_DEVICE_TO_HOST));
            CHECK_CUDA(cudaDeviceSynchronize());
        }

        CHECK_CUFFT(cufftXtFree(desc));
        CHECK_CUFFT(cufftDestroy(plan));
    }

    // ============================================================
    // 3. Derived metrics
    // ============================================================

    if (rank == 0) {
        const double local_time_per_fft = local_cufft_max / static_cast<double>(iters);
        const double dist_time_per_fft = dist_max / static_cast<double>(iters);

        double overhead_est_sec = dist_time_per_fft - local_time_per_fft;
        if (overhead_est_sec < 0.0) {
            overhead_est_sec = 0.0;
        }

        const double overhead_ratio = (dist_time_per_fft > 0.0)
            ? overhead_est_sec / dist_time_per_fft
            : 0.0;

        const double compute_ratio = (dist_time_per_fft > 0.0)
            ? local_time_per_fft / dist_time_per_fft
            : 0.0;

        const double total_points =
            static_cast<double>(nx) *
            static_cast<double>(ny) *
            static_cast<double>(nz);

        const double local_points =
            static_cast<double>(local_nx) *
            static_cast<double>(ny) *
            static_cast<double>(nz);

        const double flops_per_global_fft = 5.0 * total_points * std::log2(total_points);
        const double estimated_tflops = flops_per_global_fft / dist_time_per_fft / 1.0e12;

        const double flops_per_local_fft = 5.0 * local_points * std::log2(local_points);
        const double local_estimated_tflops = flops_per_local_fft / local_time_per_fft / 1.0e12;

        const double bytes_per_complex = sizeof(std::complex<float>);
        const double single_pass_bytes = total_points * bytes_per_complex;
        const double single_pass_gbps = single_pass_bytes / dist_time_per_fft / 1.0e9;

        printf("local_cufft_plan_time_sec,%.9f\n", local_plan_time_sec);
        printf("local_cufft_alloc_h2d_time_sec,%.9f\n", local_alloc_time_sec);
        printf("local_cufft_total_sec_max,%.9f\n", local_cufft_max);
        printf("local_cufft_total_sec_min,%.9f\n", local_cufft_min);
        printf("local_cufft_total_sec_avg_rank,%.9f\n", local_cufft_avg_rank);
        printf("local_cufft_time_per_fft_sec,%.9f\n", local_time_per_fft);
        printf("local_cufft_estimated_tflops,%.6f\n", local_estimated_tflops);

        printf("plan_time_sec,%.9f\n", dist_plan_time_sec);
        printf("alloc_h2d_time_sec,%.9f\n", dist_alloc_h2d_time_sec);
        printf("timed_total_sec_max,%.9f\n", dist_max);
        printf("timed_total_sec_min,%.9f\n", dist_min);
        printf("timed_total_sec_avg_rank,%.9f\n", dist_avg_rank);
        printf("time_per_fft_sec,%.9f\n", dist_time_per_fft);
        printf("estimated_tflops,%.6f\n", estimated_tflops);
        printf("single_pass_effective_GBps,%.6f\n", single_pass_gbps);
        printf("workspace_bytes,%zu\n", workspace);
        printf("local_elements_per_rank,%zu\n", local_elems);

        printf("comm_overhead_est_sec,%.9f\n", overhead_est_sec);
        printf("comm_overhead_ratio,%.9f\n", overhead_ratio);
        printf("comm_overhead_ratio_percent,%.3f\n", overhead_ratio * 100.0);
        printf("local_compute_ratio,%.9f\n", compute_ratio);
        printf("local_compute_ratio_percent,%.3f\n", compute_ratio * 100.0);

        if (check) {
            printf("check_first_real,%.6f\n", h_data[0].real());
        }

        fflush(stdout);
    }

    CHECK_MPI(MPI_Finalize());
    return 0;
}
