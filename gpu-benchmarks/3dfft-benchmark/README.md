# cuFFTMp FFT ベンチマーク

MPIランクにつきGPUを1枚使用し、単精度複素数の2D/3D forward FFTを計測します。3Dはサイズ固定のstrong scalingと、いずれか1軸をGPU数に比例させるweak scalingに対応します。各ランクで独立したローカルcuFFTも計測します。

## 前提と公開前の確認

- NVIDIA GPU、CUDA、cuFFT、cuFFTMp、互換性のあるNVSHMEM、MPI、Slurm、Python 3が必要です。GPU台数、ノード間ネットワーク、CUDA/NVSHMEMの組み合わせは利用環境で確認してください。
- 既存環境の NVIDIA HPC SDK 26.3、Open MPI/HPC-X、CUDA 13.1、NVSHMEM、GB200で作成したものです。`config.example.sh` のパスはaarch64用の例です。別環境は各パスやSlurmオプションの変更が必要です。
- `mpirun` の `--map-by ppr:...:node` と `-x` はOpen MPI系を前提とします。MPIとNVSHMEMは対応する組み合わせを使用してください。全ノードから同じパスでビルド済みバイナリ、設定、ライブラリ、出力先にアクセスできる必要があります。
- このコードにはリポジトリと同じ [Apache License 2.0](../../LICENSE) が適用されます。第三者ライブラリや過去の計測ログ・バイナリは含めていません。第三者依存物にはそれぞれの利用・再配布条件が適用されます。
- 出力ログにはホスト名やGPU配置、エラーメッセージ等が含まれます。結果を公開する場合は別途内容を確認してください。

## ビルド

このディレクトリで作業します。必要に応じてサイトのモジュールを読み込んでください。

```bash
cp config.example.sh config.sh
# config.sh の SDK_ROOT、CUDA_HOME、CUFFTMP_INC、CUFFTMP_LIB、
# NVSHMEM_HOME、MPI_HOME、MPICXX を環境に合わせて編集
bash build.sh
mkdir -p results
```

`config.sh` は計算ノードでも読み込まれます。環境変数 `CONFIG_FILE` で別の設定ファイルも指定できます。生成される `build/`、`results/`、`config.sh` は配布物には含めません。

## 実行

`run.sbatch` は**プロジェクトのディレクトリから** `sbatch` で投入してください。`results/` はSlurmが標準出力を開く前に作成する必要があります。以下の `YOUR_PARTITION` は利用環境のパーティション名に置き換えてください。アカウント、GPUの要求方法、CPU数、時間制限も環境に合わせて指定します。

1536³、8ノード・32 GPU、1ノード4ランクの例:

```bash
sbatch --partition=YOUR_PARTITION --nodes=8 --ntasks=32 --ntasks-per-node=4 \
  --gpus=32 --export=ALL,MODE=nvl4_ib,DIM=3,NX=1536,NY=1536,NZ=1536 \
  run.sbatch
```

IB専用設定は `MODE=ib_only` に変更します。1・2・4 GPUはそれぞれ1ノードに収め、`--ntasks`、`--ntasks-per-node`、`--gpus` をGPU数に合わせます。8・16・32 GPUでは各ノード4 GPUの場合にそれぞれ2・4・8ノードを指定します。ノードを専有して比較したい場合はサイトの方針に合わせて `--exclusive` を追加してください。

1・2・4・8・16・32 GPUの両方式を順次投入する場合は、1ノード4 GPUの環境で次を実行できます。追加引数は `sbatch` に渡されます。

```bash
bash submit_sweep.sh --partition=YOUR_PARTITION --exclusive
```

ジョブは前のジョブが終了した後に開始されます（失敗時も次を実行）。標準出力のジョブIDを記録し、Slurmの状態と各ログで全ジョブの成否を確認してください。`DIM=2 NX=1024 NY=1024 bash submit_sweep.sh ...` のように設定を引き継げます。利用サイトのGPU資源要求や課金単位を確認してから投入してください。

小さい2D計測の例:

```bash
sbatch --partition=YOUR_PARTITION --nodes=1 --ntasks=2 --ntasks-per-node=2 --gpus=2 \
  --export=ALL,MODE=ib_only,DIM=2,NX=1024,NY=1024 run.sbatch
```

3D weak scalingの例（X/Y固定、Zをランクあたり128ずつ拡張）:

```bash
sbatch --partition=YOUR_PARTITION --nodes=2 --ntasks=8 --ntasks-per-node=4 --gpus=8 \
  --export=ALL,MODE=nvl4_ib,DIM=3,NX=256,NY=256,WEAK_AXIS=z,WEAK_PER_RANK=128 \
  run.sbatch
```

`WEAK_AXIS=x` または `y` にするとその軸を `WEAK_PER_RANK × ランク数` にします。その他の軸は `NX`、`NY`、`NZ` の値です。`WEAK_AXIS=none` がサイズ固定のデフォルトです。2Dではweak scalingは指定できません。

共通の設定値:

| 変数 | 既定値 | 意味 |
|---|---:|---|
| `DIM` | 3 | 2 または 3 |
| `NX`, `NY`, `NZ` | 1536 | 全体サイズ。2Dでは `NZ=1` |
| `WARMUP`, `ITERS` | 5, 20 | ウォームアップ回数と計測回数 |
| `WEAK_AXIS` | none | none / x / y / z |
| `WEAK_PER_RANK` | 1536 | 拡張軸のランクあたりサイズ |
| `MODE` | nvl4_ib | nvl4_ib / ib_only |
| `NVSHMEM_SYMMETRIC_SIZE` | 16G | NVSHMEM対称ヒープサイズ |
| `NVSHMEM_DEBUG` | WARN | デバッグ出力レベル |

`NX` はMPIランク数で割り切る必要があります。ランク数はノード数 × ノードあたりランク数と一致させます。問題サイズとワークスペースがホスト・GPUメモリに収まるよう調整してください。MPIランクのローカル順位をGPU選択に使用します。Slurm/MPIのGPU可視性や割当を確認し、結果の `rank_info` でGPUが意図せず重複していないことを確認してください。

### 通信方式の注意

- `ib_only`: NVSHMEMのP2P、NVLS、MNNVLを無効にし、リモート通信を `ibrc` に設定します。
- `nvl4_ib`: P2P、NVLS、MNNVLを無効化せず、リモート通信を `ibrc` に設定します。NVL4を想定していますが、設定だけで実際のNVLink通信やNVLink SHARPの使用を保証するものではありません。
- 選択された経路は環境依存です。必要に応じて `NVSHMEM_DEBUG=INFO`、サイトのトポロジー・通信カウンターなどで確認してください。デバッグ出力は性能に影響することがあります。単一GPUではGPU間通信はありません。

## 結果

Slurm標準出力は `results/slurm_<job_id>.out`、各計測の詳細は `results/<job_id>_<mode>_...log` に出力します。詳細ログからCSVを生成できます。

```bash
python3 summarize.py results/*.log > results/summary.csv
```

`time_per_fft_sec` は同期後の各ランクの計測時間の最大値を反復数で割った値です。プラン作成やデータ転送は含みません。TFLOPSは `5 × N × log2(N)` の概算、GB/sは全体データ1回分を時間で割った指標であり、実測通信帯域ではありません。

`comm_overhead_est_sec` は分散FFTと各GPUでのローカルFFTの時間差を0以上に切り詰めた**概算**です。ローカルFFTは分散FFTの計算処理と同一ではないため、純粋な通信時間ではありません。

このプログラムは時間測定用であり、FFTの数値正しさは検証しません。入力を再初期化せず同一データにforward FFTを繰り返すため、反復中に値がオーバーフローする可能性があります。数値検証が必要な用途には別途正しい基準計算と検証が必要です。性能測定結果はジョブ間のノード配置やネットワーク負荷にも左右されます。
