# CUDA-Q state-vector strong-scaling benchmark

GB200 NVL4クラスタ向けの32量子ビット状態ベクトル計測です。以下の2配置を測定します。

| 配置 | 1, 2, 4, 8, 16, 32 GPUのノード数 |
|---|---|
| NVL4＋IB | 1, 1, 1, 2, 4, 8 |
| IB-only | 1, 2, 4, 8, 16, 32 |

1 MPIランクにつき1 GPUです。IB-onlyは各ノードのGPUを1個だけ使い、GPU間のノード内通信を行いません。1 GPUの場合はどちらもGPU間通信なしです。

## 要件

- NVIDIA GPUおよび対応ドライバ、CUDA 13、CUDA-aware Open MPIとUCX、Slurm。
- Python 3.11以降、`venv`、C++コンパイラ。実測環境はPython 3.12、CUDA-Q 0.15.1、cuStateVec 1.13.1、HPC-X 2.50/Open MPI 5、GB200 NVL4。
- すべての計算ノードから同一パスで見える共有ファイルシステム。
- FP64の32量子ビット状態ベクトル自体は64 GiB。作業領域などの追加メモリも必要です。

`requirements.txt` はCUDA-QとそのCUDA 13向けパッケージを固定しますが、すべての間接依存、ドライバ、MPIやUCXを固定するものではありません。インストール時に取得されるパッケージと各ノードのソフトウェア環境を別途記録してください。第三者ソフトウェアは同梱していません。

このコードにはリポジトリと同じ [Apache License 2.0](../../LICENSE) が適用されます。第三者依存物にはそれぞれの利用・再配布条件が適用されます。

## 環境構築

クラスタの手順に従い、CUDA 13とCUDA-aware HPC-X/Open MPIのモジュールをロードします。以下の `MPI_HOME` は**インストール先に合わせて**設定してください。`include/mpi.h` と `lib` または `lib64` に `libmpi.so` が必要です。`mpirun` も同じMPIを使用します。

```bash
cd statevector-benchmark
export MPI_HOME=/path/to/hpcx/ompi5
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
export MPI_PATH="$MPI_HOME"
export OPAL_PREFIX="$MPI_HOME"
export PATH="$MPI_HOME/bin:$PATH"
export LD_LIBRARY_PATH="$MPI_HOME/lib:$MPI_HOME/lib64:${LD_LIBRARY_PATH:-}"
export OMPI_CC=gcc OMPI_CXX=g++
site=$(python3 -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
bash "$site/distributed_interfaces/activate_custom_mpi.sh"
deactivate
source ./env.sh
python3 -c 'import cudaq; print(cudaq.__version__)'
mpirun --version
```

MPIプラグインは**実行時と同じMPI**に対して構築してください。コンパイラやUCXなどのライブラリパスは環境依存です。必要に応じてサイトのモジュール設定を使用してください。`.venv` の移動やMPIの変更後はプラグインを再構築します。`CUDAQ_VENV` で `.venv` 以外の環境も指定できます。

## 実行

上記のモジュールと `MPI_HOME` を設定したシェルで、**このディレクトリから**投入してください。各スクリプトの `YOUR_PARTITION` を利用環境のパーティション名に変更するか、`sbatch --partition=...` で指定してください。Slurmが環境変数をジョブに引き継ぐ設定が必要です。出力はデフォルトの `slurm-<jobid>.out` です。

```bash
sbatch run_nvl4.sbatch
sbatch run_ibonly.sbatch
```

既定ではノードを排他確保します。NVL4＋IBは8ノード32 GPU、IB-onlyは32ノード128 GPUを確保し、そのうち32 GPUを使用します。資源要求・課金規則・ジョブ時間は施設に合わせて確認してください。`--gpus` は**ジョブ全体のGPU数**です。たとえば1ノードのみの確認は次のとおりです。

```bash
STRONG_Q=16 STRONG_PSET='1 2 4' \
  sbatch --nodes=1 --gpus=4 --time=00:10:00 run_nvl4.sbatch
STRONG_Q=16 STRONG_PSET='1' \
  sbatch --nodes=1 --gpus=4 --time=00:10:00 run_ibonly.sbatch
```

SlurmのGPU可視性やcgroupの設定は施設に依存します。この実装はノード内のローカルランク0〜3をGPU番号0〜3に対応させます。各プロセスが意図したGPUを使うことを初回実行時に確認してください。GPU番号が再割当てされる環境では `gpu_bind.sh` の調整が必要です。

## 計測条件と設定

既定はFP64、32量子ビット、`layered` 8層、1000 shots、ウォームアップ1回後に3回測り、rank 0の `cudaq.sample` 所要時間の最短値を出力します。回路構築、状態ベクトル処理、サンプリングを含む呼び出し全体の時間であり、純粋なゲート実行時間ではありません。測定値は同期や他ランクの最大時間を別途集約していません。

環境変数 `STRONG_Q`, `STRONG_PSET`, `BENCH` (`layered` または `ghz`), `LAYERS` で条件を変更できます。GPU数は1, 2, 4, 8, 16, 32のみ対応し、割当ノードが不足するとエラーにします。

各層は全量子ビットへのH、隣接CNOT、および最後から最初へのCNOTです。`gates` は回路の概算ゲート数で、コンパイル後の実ゲート数ではありません。

- NVL4＋IB: 1ノードはUCX protocol v2、複数ノードは旧protocolと `CUDAQ_GPU_FABRIC=NVL`、4 IBポートを既定とします。`SINGLE_NODE_UCX_NET_DEVICES`, `MULTI_NODE_UCX_NET_DEVICES`, `MULTI_NODE_UCX_MAX_RNDV_RAILS` で変更できます。
- IB-only: `UCX_TLS=rc,cuda_copy,self` と単一IBポートを使用します。`IB_UCX_NET_DEVICES` でポートを変更できます。

NIC名・ポート・UCX設定は環境固有です。設定済みの `UCX_TLS` なども挙動に影響します。記録された条件を確認し、使用する通信経路と速度を各環境で検証してください。両方式はUCX設定やノード数が異なるため、速度差をNVLinkの有無だけに帰属できません。

## 結果

```bash
grep '^RESULT,' slurm-<jobid>.out
```

列は `RESULT,bench,nqubits,ranks,precision,layers,gates,best_sec,local_gb` です。`local_gb` は状態ベクトル本体の計算値（10進GB/GPU）で、実際のピークメモリ使用量ではありません。個別条件で失敗すると `RESULT_FAIL` が出力され、ジョブは非ゼロで終了します。外部公開前に出力ログに含まれるホスト名や環境情報を確認してください。
