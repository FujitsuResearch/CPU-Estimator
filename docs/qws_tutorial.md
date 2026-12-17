# 性能情報取得・性能推定ツールについてのチュートリアル

---

## 1. はじめに
### 1.1. クイックスタート

本セクションでは、性能情報取得・性能推定ツール`CPU-Estimator`を用いて、ベンチマークアプリケーションQWSの性能情報を取得し、性能推定を行う一連のプロセスを迅速に体験するための手順を説明します。  
詳細な説明は後続のセクションを参照してください。

**前提**:  
* 性能情報取得・性能推定ツールがCPU-Estimator/ディレクトリ(以降、${CPUESTIMATOR_DIR}とします)に配置済みであること。
* QWSがビルド済みであり、実行ファイルmainが生成されていること。
* 必要な環境変数（BINARY_NAMEなど）が設定済みであること。

**手順**:  
1. **QWSをビルドします**  
    詳細は「2.3.3. QWSのビルド」を参照してください。

2. **ハイコア (72コア) での性能情報取得**
    ```bash
    # MPIライブラリ解決のため、MPIコンパイラ環境を設定 (例: nvhpc/25.1)
    $ module load nvhpc/25.1

    # 実行するQWSバイナリのパスを環境変数に設定
    $ export BINARY_NAME='./main'

    # OMP_NUM_THREADSをハイコア数(72)に設定
    $ export OMP_NUM_THREADS=72

    # 性能情報取得ツールを実行
    $ ${CPUESTIMATOR_DIR}/collect/mpi_performance_collect.sh mpirun -n 1 --bind-to core --map-by ppr:1:node:PE=72 numactl -C 0-71 ${BINARY_NAME} 32 6 4 3 1 1 1 1 -1 -1 6 50
    ```
    このコマンドにより生成されるJSONファイルを、`HIGH_CORE_DATA.json`と仮定します。

3. **ローコア (36コア) での性能情報取得**
    ```bash
    # OMP_NUM_THREADSをローコア数(36)に設定
    $ export OMP_NUM_THREADS=36

    # 性能情報取得ツールを実行
    $ ${CPUESTIMATOR_DIR}/collect/mpi_performance_collect.sh mpirun -n 1 --bind-to core --map-by ppr:1:node:PE=72 numactl -C 0-35 ${BINARY_NAME} 32 6 4 3 1 1 1 1 -1 -1 6 50
    ```
    このコマンドにより生成されるJSONファイルを、`LOW_CORE_DATA.json`と仮定します。

4. **性能推定の実行**
    ```bash
    # 結合されたJSONファイルを用いて性能推定を実行
    $ python3 ${CPUESTIMATOR_DIR}/estimate/performance_estimate.py HIGH_CORE_DATA.json LOW_CORE_DATA.json -e 144
    ```
    `LOW_CORE_DATA.json`と、`HIGH_CORE_DATA.json`の順番は問いません。どちらを先に指定しても同じ結果になります。
    このコマンドにより、推定結果のJSONファイル (`estimate_YYYYmmddHHMMSS_UUID.json`) とテキストファイル (`estimate_YYYYmmddHHMMSS_UUID.txt`) が生成されます。

### 1.2. 本チュートリアルについて
#### 1.2.1. 目的

本チュートリアルは、性能情報取得ツールと性能推定ツールを用いて、ベンチマークアプリケーションの性能情報を取得し、その情報に基づいて性能推定を行う方法を習得することを目的としています。
具体的には、理化学研究所が公開しているベンチマークアプリケーションQWSを例に、ツールの適用方法を解説します。

#### 1.2.2. 対象読者

本チュートリアルは、Linux環境において、アプリケーション開発、性能最適化、システムチューニングなどに携わる方を対象としています。

#### 1.2.3. 前提知識

本チュートリアルを最大限に活用するためには、以下の知識があることが望ましいです。
*   Linuxの基本的なコマンド操作（ファイル操作、プロセス管理など）
*   シェルスクリプトの基本的な読み書き
*   perfの基本的な概念と使用方法
*   Pythonの基本的な文法（性能推定ツールがPythonで実装されているため）

### 1.3. 性能情報取得・性能推定ツールの概要
#### 1.3.1. ツールの目的

本ツール群は、指定されたアプリケーションの性能特性を分析し、将来的な性能改善の可能性を評価することを目的としています。
性能情報取得ツールは、Linuxの`perf`コマンドを基盤として、アプリケーション実行時のハードウェアイベントカウンタ情報などを収集し、JSON形式で出力します。
性能推定ツールは、このJSON形式の性能情報を入力として受け取り、アムダールの法則に基づいてアプリケーションの関数毎の実行時間を推定します。

#### 1.3.2. 本チュートリアルで扱う例

本チュートリアルでは、理化学研究所が公開しているベンチマークアプリケーションQWSを具体的な例として取り上げます。
本チュートリアルを通じて、QWSの性能情報を取得し、そのデータを用いて性能推定を行う一連のプロセスを実践的に学びます。

## 2. 準備
### 2.1. 動作環境

本チュートリアルは、以下の環境を前提としています。

*   **マシン**: NVIDIA Grace Hopper Superchip (GH200)
*   **OS**: Ubuntu 24.04.4 LTS
*   **必要なコマンド・パッケージ**:
    *   `perf`コマンド: `linux-tools-common`パッケージ
    *   `lscpu`コマンド: `util-linux`パッケージ
    *   `uuidgen`コマンド: `uuid-runtime`パッケージ
    *   その他、`awk`, `grep`, `sed`, `sort`, `head`, `rm`, `tee`, `date`, `basename`, `dirname`, `readlink` などの標準的なシェルコマンド
*   **Python**: Python 3.8 以降(標準ライブラリのみを使用しているため、追加の pip install は不要)
*   **MPI実装**: OpenMPI
*   **MPI向けのC++コンパイラ**: QWSのビルドに必要なMPI対応のC++コンパイラ (例: `mpicxx`コマンドが利用可能なOpen MPIやMPICHなど)
*   **Git**: QWSリポジトリのクローンに必要

### 2.2. 性能情報取得・性能推定ツールの準備

本ツール群を任意のディレクトリに配置します。  
例: ディレクトリ`CPU-Estimator`に配置する
```
CPU-Estimator/
|-- collect
|   |-- enviroment_set.sh
|   |-- mem_band_check.sh
|   |-- mpi_performance_collect.sh -> performance_collect.sh
|   |-- perf_aggregate.py
|   |-- perf_common.sh
|   |-- performance_collect.sh
|   |-- run_appli.sh
|   |-- run_perf.sh
|   `-- run_wrapper.sh
`-- estimate
    |-- perf_analysis.py
    |-- perf_estimate.py
    |-- perf_estimate_common.py
    `-- performance_estimate.py
```

### 2.3. QWSの準備
#### 2.3.1. QWSの概要

QWSは、富岳の性能を最大限に引き出すために開発された、格子量子色力学(LQCD)シミュレーション用の計算ライブラリです。C/C++で記述され、富岳の広いSIMD幅に最適化されたデータレイアウトと演算処理により、高い実行効率と性能を実現しています。

#### 2.3.2. QWSの入手方法

QWSのソースコードは、GitHubのリポジトリからクローンして入手します。  
```
$ git clone https://github.com/RIKEN-LQCD/qws.git
```

#### 2.3.3. QWSのビルド

QWSのビルドには、C++コンパイラが必要です。ここでは、基本的なビルド手順を示します。  

1. **QWSディレクトリへ移動:**  
    ```
    $ cd qws
    ```

2. **コンパイラ設定**  
    MPI向けC++コンパイラが使用できるよう設定します。  
    環境にあわせ、moduleコマンドなどで設定します。  
    例: NVHPC 25.1をmoduleコマンドで設定する
    ```
    $ module load nvhpc/25.1
    ```

3. **ビルドの実行**  
    makeコマンドを実行します。各種設定は引数で渡します。  
    例: makeコマンド実行
    ```
    $ make -j 8 fugaku_benchmark= omp=1  compiler=openmpi-gnu arch=skylake rdma= mpi=1 powerapi=
    ```
    - **-j 8**: 8つのジョブを並行して実行することで、ビルド時間を短縮します。
    - **omp=1**: OpenMPによるスレッド並列を有効にします。
    - **mpi=1**: MPIを有効にします。
    - **arch=skylake**: qwsはGPU非対応のため、汎用設定として"skylake"を渡します。
  
4. **ビルドの確認**  
    ビルドが成功すると、実行ファイル`main`が作成されます。
    ```
    $ ls -l main
    -rwxr-xr-x 1 user group 1138760  XXX XX XX:XX main
    ```

## 3. 性能情報取得ツール
### 3.1. 基本コマンド

性能情報取得ツールは、`performance_collect.sh`(またはMPIモード用のシンボリックリンク`mpi_performance_collect.sh`)を実行することで利用します。  
`${CPUESTIMATOR_DIR}`は、「2.2. 性能情報取得・性能推定ツールの準備」で展開したディレクトリ(CPU-Estimator/)の場所を示します。
```
${CPUESTIMATOR_DIR}/collect/performance_collect.sh [アプリケーション実行コマンド]
# またはMPIアプリケーションの場合
${CPUESTIMATOR_DIR}/collect/mpi_performance_collect.sh [MPIアプリケーション実行コマンド]
```
[アプリケーション実行コマンド] には、測定対象のアプリケーションとその引数を指定します。  
[MPIアプリケーション実行コマンド]には、`mpirun`などのMPIランチャーコマンドを含めて、測定対象のアプリケーションとその引数を指定します。

### 3.2. 環境変数

性能情報取得ツールは、いくつかの環境変数を設定することで動作をカスタマイズできます。詳細については、ツールのドキュメント(docs/how_to_use.md)を参照してください。

### 3.3. 実行例

QWSはMPIアプリケーションであり、本ツールはMPIモードで動作させる必要があります。また、性能推定ツールがコア数の多いデータと、少ないデータを利用するため、`OMP_NUM_THREADS`を明示的に設定し、2回に分けて性能情報を取得します。

ここでは、GH200のハイコア数(72コア)とローコア数(36コア)の実行例を示します。

**QWSの実行ファイルについて**:  
QWSの実行には、格子サイズなどの引数が必要です。以下の例では、32 6 4 3 1 1 1 1 -1 -1 6 50という引数を使用します。  

**`numactl`コマンドの使用について**:  
`numactl`コマンドは、CPUコアをバインドするために使用します。これにより、アプリケーションの性能を安定させ、性能測定時のブレを抑止する効果が期待できます。特にコア数を多く持つGH200のような環境では、正確な性能測定のために重要となります。

**実行手順**:

1. **QWSディレクトリへ移動**:  
    「2.3.3. QWSのビルド」によりビルドしたQWSディレクトリに移動します。
    ```
    $ cd qws
    ```

2. **ハイコア (72コア) での性能情報取得**:
    `OMP_NUM_THREADS`を72に設定し、`mpi_performance_collect.sh`を実行します。`BINARY_NAME`には、`mpirun`が起動する実際のバイナリ名(ここでは`./main`)を指定します。

    ```bash
    # MPIライブラリ解決のため、MPIコンパイラ環境を設定
    $ module load nvhpc/25.1

    # 実行するQWSバイナリのパスを環境変数に設定
    $ export BINARY_NAME='./main'

    # OMP_NUM_THREADSをハイコア数(72)に設定
    $ export OMP_NUM_THREADS=72

    # 性能情報取得ツールを実行
    $ ${CPUESTIMATOR_DIR}/collect/mpi_performance_collect.sh mpirun -n 1 --bind-to core --map-by ppr:1:node:PE=72 numactl -C 0-71 ${BINARY_NAME} 32 6 4 3 1 1 1 1 -1 -1 6 50
    ```
    この実行により、`main_MPI_N1_P1_T72_YYYYmmddHHMMSS_UUID.json`のようなJSONファイルが生成されます。このファイルを **`HIGH_CORE_DATA.json`** と仮定します。

3. **ローコア (36コア) での性能情報取得**:
    次に、OMP_NUM_THREADSを36に設定し、同様にmpi_performance_collect.shを実行します。
    ```bash
    # OMP_NUM_THREADSをローコア数(36)に設定
    $ export OMP_NUM_THREADS=36

    # 性能情報取得ツールを実行
    $ ${CPUESTIMATOR_DIR}/collect/mpi_performance_collect.sh mpirun -n 1 --bind-to core --map-by ppr:1:node:PE=72 numactl -C 0-35 ${BINARY_NAME} 32 6 4 3 1 1 1 1 -1 -1 6 50
    ```
    この実行により、`main_MPI_N1_P1_T36_YYYYmmddHHMMSS_UUID.json`のようなJSONファイルがもう一つ生成されます。このファイルを **`LOW_CORE_DATA.json`** と仮定します。

    これら`HIGH_CORE_DATA.json`、`LOW_CORE_DATA.json`が、次のステップである性能推定ツールの入力として使用されます。

## 4. 性能推定ツール
### 4.1. 基本コマンド
性能推定ツールは、performance_estimate.pyスクリプトを実行することで利用します。  
`${CPUESTIMATOR_DIR}`は、「2.2. 性能情報取得・性能推定ツールの準備」で展開したディレクトリ(CPU-Estimator/)の場所を示します。
```
$ python3 ${CPUESTIMATOR_DIR}/estimate/performance_estimate.py [入力JSONファイル] [入力JSONファイル] -e [推定コア数] [オプション]
```
* [入力JSONファイル] には、「3. 性能情報取得ツール」で生成したハイコアJSONファイル、ローコアJSONファイルの二つを指定します。
* [入力JSONファイル]の順番は問いません。どちらを先に指定しても同じ結果になります。
* [入力JSONファイル] [入力JSONファイル] -e [推定コア数]は指定必須の引数となります。

### 4.2. オプション

性能推定ツールは、いくつかのオプションを指定することで動作をカスタマイズできます。詳細については、ツールのドキュメント(docs/how_to_use.md)を参照してください。

### 4.3. 実行例

「3. 性能情報取得ツール」で生成したJSONファイルを基に、性能推定ツールを実行します。このツールは、入力されたハイコアとローコアのデータからアプリケーションの並列化特性を分析し、指定されたコア数での性能を推定します。

**実行手順**:  
「3. 性能情報取得ツール」で生成されたJSONファイルを、性能推定ツールの入力として使用します。
```
$ python3 ${CPUESTIMATOR_DIR}/estimate/performance_estimate.py HIGH_CORE_DATA.json LOW_CORE_DATA.json -e 144
```
* `HIGH_CORE_DATA.json`: 「3. 性能情報取得ツール」で生成されたJSONファイルです。
* `LOW_CORE_DATA.json`: 同上
* `-e 144`: 推定コア数として、144を指定しています。

**生成されるファイル**:  
このコマンドを実行すると、以下の2種類のファイルが生成されます。  
1. **推定結果JSONファイル**:  
    推定された性能情報がJSON形式で出力されます。デフォルトのファイル名はestimate_YYYYmmddHHMMSS_UUID.jsonとなります。このファイルには、ハイコア、ローコア、および推定コア数での各関数の実行時間やイベント情報が構造化されて格納されます。

2. **推定結果テキストファイル**:
    推定結果が可視化されたテキスト形式で出力されます。デフォルトのファイル名はestimate_YYYYmmddHHMMSS_UUID.txtとなります。このファイルは、各関数のローコア、ハイコア、推定コア数での実行時間、およびハイコアでのイベント情報が表形式でまとめられており、人間が直接内容を確認するのに適しています。
    出力例を以下に示します。
    ```
                        |                    Measurement                    |        Estimated        | Adjusted |
    --------------------------------------------------------------------------------------------------------------
                        |    36 core time(sec)    |    72 core time(sec)    |   144 core time(sec)    |          |
    (ApplicationTotal)  |                   12.42 |                    7.65 |                    5.37 |          |
    fload1_s_(pred_t con|                    3.13 |                    1.54 |                    0.77 |    *     |
    fmadd_s(pred_t const|                    1.44 |                    0.86 |                    0.57 |          |
    hxiMasterWaitHostTre|                    0.69 |                    0.57 |                    0.51 |          |
    __memcpy_sve        |                    1.04 |                    0.56 |                    0.32 |          |
    fmadd_d(rvecd_t cons|                    0.41 |                    0.45 |                    0.45 |    *     |
    _INTERNAL_11_deo_in_|                    0.35 |                    0.43 |                    0.43 |    *     |
    (略)
    ```

## 5. トラブルシューティング

ツールの使用中に問題が発生した場合は、ツールのドキュメント(docs/how_to_use.md)のトラブルシューティングを参照してください。

---

