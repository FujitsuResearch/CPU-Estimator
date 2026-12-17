# 0.はじめに

本書は、実行プログラムの性能データを収集する **「性能情報取得ツール」** および、そのデータをもとに異なるコア数でのCPU実行時間を推定する **「性能推定ツール」** の使用方法について説明する。

---

## 1.性能情報取得ツール

### 1.1.概要

指定された実行ファイルの性能情報(実行時間、ハードウェアイベント値)を計測し、取得する。
perfによる性能情報の採取対象は、計測対象プロセスのマスタースレッドであり、全スレッドを個別に採取するものではない。MPIの場合はrank 0とみなしたプロセスを対象とする。

### 1.2.前提条件

本ツールは以下の環境で動作確認済み。

*   **マシン**: NVIDIA Grace Hopper Superchip (GH200)
*   **OS**: Ubuntu 24.04.4 LTS
*   **必要なコマンド・パッケージ**:
    *   `perf`コマンド: `linux-tools-common`パッケージ
    *   `lscpu`, `setsid`コマンド: `util-linux`パッケージ
    *   `uuidgen`コマンド: `uuid-runtime`パッケージ
    *   その他、`awk`, `grep`, `sed`, `sort`, `head`, `rm`, `tee`, `date`, `basename`, `dirname`, `readlink` などの標準的なシェルコマンド
*   **Python**: Python 3.8 以降(標準ライブラリのみを使用しているため、追加の pip install は不要)
*   **MPI実装**: OpenMPI

### 1.3.ファイル構成

```text
collect/
|-- performance_collect.sh
|-- mpi_performance_collect.sh -> performance_collect.sh (シンボリックリンク)
|-- perf_common.sh
|-- enviroment_set.sh
|-- run_appli.sh
|-- mem_band_check.sh
|-- run_perf.sh
|-- run_wrapper.sh
`-- perf_aggregate.py
```

### 1.4.環境設定

本ツールは性能情報として、perfコマンドによりハードウェアイベントを計測する。利用者は、解析の目的に応じて、**「計測対象とするハードウェアイベントの選択」** および、プログラムの特定の処理区間のみを抽出して計測する **「区間指定機能」** の2点を設定することができる。

* **設定するハードウェアイベントについて**<br>
  計測対象とするハードウェアイベントの設定は、`enviroment_set.sh` 内の配列変数 `RECORD_EVENTS` を修正することで行う。

  - 必須: `“cycles"` (実行時間の算出に必要なため)
  - 追加: 任意のイベントをスペース区切りで追加する
  - 設定方法: 実行環境において `perf list` コマンドを実行して確認する
    ```bash
     $ perf list
    ```

* 設定例  
  ("cycles" "instructions" "branches" "cache-misses"の4つのイベントを設定する例)
  ```bash
   $ vi ./collect/enviroment_set.sh
   :
  RECORD_EVENTS=("cycles" "instructions" "branches" "cache-misses")
   :
  ```

  【設定したイベントの数について】 設定したイベントの数によっては、本ツールがperfコマンドを複数回実行することがある。perfコマンドが1度に取得できるイベントの数に限りがあるため。設定されたイベントすべてを計測するよう複数回実行する。

* **区間指定機能について**<br>
  アプリケーション全体ではなく、特定の処理区間のみを計測したい場合に利用する。本機能は、perf のFIFOコントロール機能を利用して、外部から計測の開始(enable)と停止(disable)を制御する仕組みである。
  - 利用するには、環境変数 `CE_REGION_MODE="TRUE"` を設定し、アプリケーション側で専用の関数(またはサブルーチン)を用いて計測区間を指定する必要がある。
  - 詳細な実装方法およびビルド手順については、末尾の **「付録：区間指定機能の利用手順」** を参照すること。

### 1.5.使用方法

用途に応じて、次の2つのスクリプトいずれかを選択し起動する。

#### performance_collect.sh

性能情報取得対象のプログラムが非MPIプログラムの場合に使用する。  
本スクリプトには、性能情報取得対象のプログラムの起動形式に応じて2通りの実行方法がある。

* 方法1: プログラム(バイナリ)を直接指定する場合  
  性能情報取得対象が実行ファイル形式であり、直接引数として渡せる場合。
  ```bash
  $ ./collect/performance_collect.sh <実行ファイル>
  ```
* 方法2: ラッパースクリプト経由で実行する場合  
  性能取得対象が別のスクリプトの中で実行される構成の場合。環境変数 BINARY_NAME で対象を指定してから実行する。(例: <実行ファイル>の中からa.outが実行される場合)
  ```bash
  $ BINARY_NAME=./a.out ./collect/performance_collect.sh <実行ファイル>
  ```

#### mpi_performance_collect.sh

性能情報取得対象のプログラムがMPIプログラムの場合に使用する。
```bash
$ BINARY_NAME=./mpi.out ./collect/mpi_performance_collect.sh <実行ファイル>
```

MPI rank 0 とみなしたプロセスの環境変数から以下の情報を自動取得する。

* 総MPIプロセス数
  `OMPI_COMM_WORLD_SIZE` または `PMI_SIZE`
* 1ノードあたりのプロセス数
  `OMPI_COMM_WORLD_LOCAL_SIZE` または `MPI_LOCALNRANKS`
* スレッド数
  `OMP_NUM_THREADS`(取得できない場合は1とみなす)

これらの情報は、生成されるJSONファイルへデータとして、`mpi_exec_config` および `mpi_rank_info` に記録される。
JSON構造の例を以下に示す。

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
  "function_info": { ... }
}
```

* 【注意】
  * <実行ファイル>がスクリプトの場合、先頭行には #!/bin/bash などのシバンを必ず記述する。シバンが存在しないスクリプトは、本ツールで正常に計測することができないため。
  * MPIプログラム実行の場合、非MPIプログラム実行の場合と同様の精度で情報採取が行えないため、測定結果の保証ができない旨のワーニングメッセージが出力される。
  * プロセス数が均等でない配置の場合、JSONファイルのデータ内のノード数と、JSONファイル名に含まれるノード数が正しくない場合がある。
  * 性能情報取得ツールとMPI rank 0は、同じノードで実行する。また、本ツールは対象バイナリのプロセスのうち、PIDが最小のものをrank 0とみなして計測する。実際のrank 0のPIDが最小でない場合、別のrankを計測し、JSONにもrank 0として記録する。同名バイナリの別ジョブとの同時実行も避ける。
  * perf計測時のアプリケーションは独立したセッションで起動され、制御端末を持たない。perf recordが失敗した場合、そのローカルのプロセスグループを終了する。MPIの別ノードのプロセスの終了はMPIランチャーの動作に依存するため、必要に応じてジョブの状態を確認する。
  * 本ツールでは、`OMP_NUM_THREADS`に正の整数を1つ指定する。カンマ区切りのリスト形式(例：OMP_NUM_THREADS=2,1)はサポートしていない。
  * 非MPIプログラムで`CE_AUTO_MODE`が無効の場合、`OMP_NUM_THREADS`を明示的に指定する。未設定または空の場合、計測を開始せずエラー終了する。
  * `OMP_NUM_THREADS`が未設定の場合、本ツールは各MPIプロセスのスレッド数を1として記録する。MPIとOpenMPを組み合わせる場合は、`OMP_NUM_THREADS`に各プロセスで使用するスレッド数を正の整数で明示的に指定する。プログラム内の`num_threads句`や`omp_set_num_threads()`などにより実際のスレッド数が指定値と異なる場合、記録されたコア数や性能推定結果が不正確になる。

* 【環境変数の設定について】
  * BINARY_NAME 以外にも、出力先や計測間隔などを制御する環境変数がある。詳細は、後述の 1.7.環境変数 を参照。

### 1.6.引数

#### performance_collect.sh/mpi_performance_collect.sh

|引数|必須/任意|説明|
|-|-|-|
|<実行ファイル>|必須|性能情報取得対象のプログラム(バイナリまたはスクリプト)のパスを指定|

【注意】<実行ファイル>には、事前に実行権限(chmod +x)を付与しておく。
実行ファイルに渡す引数も続けて指定できる。空白を含む引数や空文字はシェルで引用して指定する。

```bash
./collect/performance_collect.sh ./app "argument with spaces" ""
```

### 1.7.環境変数

#### performance_collect.sh/mpi_performance_collect.sh

以下の環境変数は、必須と明記された条件を除き任意である。任意の環境変数は、必要に応じて設定する。

|環境変数名|説明|デフォルト値|
|-|-|-|
|KEEP\_TMP|性能情報に関する一時ファイルを削除せずにカレントディレクトリに残すかを設定する。<br> - "TRUE":残す <br> - "FALSE":残さない|"FALSE"|
|RUN\_ASIS\_AGAIN|非MPIの自動モードでメモリバンド幅ネックと判断してスレッド数を減らしたとき、perfを使用せずに<実行ファイル>を再実行するか設定する。<br> - "TRUE":再実行する <br> - "FALSE":再実行しない|"TRUE"|
|BINARY\_NAME|MPIプログラムの計測、およびラッパースクリプト内で実行されるバイナリの計測には必須。相対パスまたは絶対パスにかかわらず、スクリプト内やMPI起動コマンドに記載されているバイナリの実行パスをそのまま設定する。|(未定義)|
|OMP\_NUM\_THREADS|非MPIの手動モードでは必須。使用するスレッド数を正の整数で指定する。MPIでは取得できない場合、1スレッドとして記録する。非MPIの自動モードでは本ツールが設定する。|(未定義)|
|SAMPLING\_FREQ|perf record(性能情報取得)のサンプリング周波数を設定する。サンプリング周波数には、1秒間に行うサンプリング回数を設定する。|100|
|THRESHOLD\_SECONDS|<実行ファイル>の実行時間を整数秒で計測し、本環境変数に設定した時間以下の場合に処理を中断する。単位は秒。整数で設定する。|5|
|THRESHOLD\_BW\_RATIO|<実行ファイル>の性能が、メモリバンド幅ネックとなっているかを判断する閾値を設定する。<実行ファイル>のメモリスループットの、Grace諸元(メモリバンド幅)に対する比率で設定する。|0.70|
|MBW\_WARN\_AS\_ERR|MPIまたは非MPIの手動モードで、<実行ファイル>の性能がメモリバンド幅ネックと判断された場合の警告を、エラーとして扱うかを設定する。<br> - “TRUE” : エラーとして扱う <br> - "FALSE" : 警告として扱う <br> |"FALSE"|
|SYSTEM\_NAME|ツールを実行するシステム名を設定する。"GH200"の場合、<実行ファイル>の性能が、メモリバンド幅ネックとなっているかチェックを行う。デフォルト値、または"GH200"以外の場合、ワーニングメッセージを表示し、チェックを行わない。|"GENERIC"|
|CE\_AUTO\_MODE|非MPIプログラムのコア数の自動設定を有効にする。<br> 有効にした場合、実行マシンの物理コア数が`OMP_NUM_THREADS`に設定される。メモリバンド幅ネックと判断された場合はコア数を半減してチェックを繰り返し、0になった場合はエラー終了する。その後、決定したコア数とその半数を設定した計測が連続で実行される。MPIでは自動設定は行わない。<br> - “TRUE” : 自動設定を有効にする <br> - "FALSE" : 自動設定を無効にする |"FALSE"|
|CE\_REGION\_MODE|区間指定機能を使用するか設定する。<br> - "TRUE": 使用する <br> - "FALSE": 使用しない|"FALSE"|
|CE\_PERF\_CTL\_FILE|perfの制御ファイルとして使用する **名前付きパイプ(FIFO)** のパスを指定する。指定しない場合は、カレントディレクトリの perf_ctl を使用する。指定パスが既に存在する場合は削除せずエラー終了する。|(未定義)|

### 1.8.実行例

#### performance_collect.sh

* 実行コマンド例  
  
  (コア数に72を設定、直接実行するファイルを設定し計測する例)
  ```bash
  $ export OMP_NUM_THREADS=72
  $ ./collect/performance_collect.sh ./stream_c.exe
  ```

  (コア数に72を設定、サンプリング周波数に200を設定し計測する例)
  ```bash
  $ export OMP_NUM_THREADS=72
  $ SAMPLING_FREQ=200 ./collect/performance_collect.sh ./stream_c.exe
  ```

  (コア数に72を設定、指定したスクリプト内のstream_c.exeを設定し計測する例)
  ```bash
  $ cat run.sh
  #!/bin/bash
  /path/to/stream_c.exe
  $
  $ export OMP_NUM_THREADS=72
  $ BINARY_NAME=/path/to/stream_c.exe ./collect/performance_collect.sh ./run.sh
  ```

  (コア数に72を設定、システム名にGH200を設定し計測する例)
  ```bash
  $ export OMP_NUM_THREADS=72
  $ SYSTEM_NAME="GH200" ./collect/performance_collect.sh ./stream_c.exe
  ```
  (区間指定機能を有効に設定し、計測する例)
  ```bash
  $ export OMP_NUM_THREADS=72
  $ CE_REGION_MODE=TRUE ./collect/performance_collect.sh ./stream_c.exe
  ```

  (自動でコア数を設定し、自動で設定したコア数とその半数のコア数を連続で実行する例)
  ```bash
  $ CE_AUTO_MODE="TRUE" ./collect/performance_collect.sh ./stream_c.exe
  ```

* 期待される結果  

  - CE_AUTO_MODE="FALSE"の場合 
    実行完了後、カレントディレクトリに1つのJSONファイルが生成される。  
    生成されるJSONファイルのファイル名規則は次の通り。

    `[<実行ファイル>]_NOMPI_T<threads>_[YYYYmmddHHMMSS]_[UUID].json`  

    - `<実行ファイル>` : 実行ファイル名
    - `<threads>` : スレッド数

  - CE_AUTO_MODE="TRUE"の場合 
    実行完了後、カレントディレクトリに2つのJSONファイルが生成される。  
    生成されるJSONファイルのファイル名規則は次の通り。

    1.`[<実行ファイル>]_NOMPI_T<threads>_[YYYYmmddHHMMSS]_[UUID].json`  
    2.`[<実行ファイル>]_NOMPI_T<threads>_[YYYYmmddHHMMSS]_[UUID].json`  

    - `<実行ファイル>` : 実行ファイル名
    - `<threads>` : スレッド数

    1.は自動で決定したコア数を設定して<実行ファイル>を実行し、性能情報を取得したJSONファイル。コア数は実行環境の物理コア数から始まり、メモリバンド幅のチェックにより減らされる場合がある。

    2.は1.のコア数の半分(端数切り捨て)を設定して<実行ファイル>を実行し、性能情報を取得したJSONファイル。
 
#### mpi_performance_collect.sh
 
* 実行コマンド例  
  
  (MPIジョブスクリプト内のstream_mpi.exeを設定し計測する例)
  ```bash
  $ cat run.sh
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
  
  $ sbatch run.sh
  ```

* 期待される結果  

  実行完了後、カレントディレクトリに1つのJSONファイルが生成される。  
  生成されるJSONファイルのファイル名規則は次の通り。

  `[<実行ファイル>]_MPI_N<nodes>_P<procs>_T<threads>_[YYYYmmddHHMMSS]_[UUID].json`

  - `<実行ファイル>` : 実行ファイル名
  - `<nodes>` : 使用したノード数
  - `<procs>` : MPI総プロセス数
  - `<threads>` : スレッド数

## 2.性能推定ツール

### 2.1.概要

入力されたJSONファイルの解析を行い、収集した性能情報にアムダール式を適用し、実行時間を推定する。

### 2.2.前提条件

本ツールは以下の環境で動作確認済み。

* OS: Linux(Ubuntu 24.04.3 LTS)
* python: 3.8以上 (標準ライブラリのみを使用しているため、追加の pip install は不要)

### 2.3.ファイル構成

```text
estimate/
|-- performance_estimate.py
|-- perf_analysis.py
|-- perf_estimate.py
`-- perf_estimate_common.py
```

### 2.4.使用方法

本ツールは、性能情報取得ツールにより生成された2つのJSONファイルを入力する。
```bash
$ python3 ./estimate/performance_estimate.py [JSONファイル] [JSONファイル] -e [推定コア数]
```

* 【注意】入力するJSONファイルについて
  本ツールは、**同一条件で生成された2つの性能情報(JSON)** を入力として推定を行う。
  以下の条件が揃っているJSONファイルを組み合わせる必要がある。
  * 同一のプログラムを実行して生成したJSON
  * 同一のCPUアーキテクチャ上で生成したJSON
  * 同一の並列実行モデル (MPI / 非MPI など) で生成したJSON

  **入力するJSONの種別を厳密にはチェックしない。 そのため、以下のようにJSONを混在させてもエラーにはならないが、推定結果は無意味または不正確となる。**
  * MPIプログラムの実行で生成したJSONと、非MPIプログラムの実行で生成したJSONを混在して入力する
  * 異なるプログラムで生成したJSONを混在して入力する  
    (例: `qws` を実行して生成したJSONと、`stream` を実行して生成したJSONを組み合わせる)
  * 異なるCPUアーキテクチャで生成したJSONを混在して入力する  
    (例: Intel CPUで生成したJSONと、ARM CPUで生成したJSONを組み合わせる)

### 2.5.引数

|引数|必須/任意|説明|デフォルト|
|-|-|-|-|
|<JSONファイル>|必須|性能情報取得ツールが生成したJSONファイルを2つ指定する。JSONファイルの順番は問わない。|-|
|-e|必須|推定するCPUのコア数を、正の整数値で指定する。|-|
|-l|任意|推定結果を出力するテキストファイルに記述する関数の個数の上限を、正の整数値で指定する。|(上限なし)|
|-o|任意|推定結果を出力するJSONファイル名を指定する。|`"estimate"_[YYYYmmddHHMMSS]_[UUID].json`|
|-t|任意|推定結果を出力するテキストファイル名を指定する|`"estimate"_[YYYYmmddHHMMSS]_[UUID].txt`|
|-v|任意|推定の計算の詳細を標準出力へ出力する。|(無効)|
|--split-table, --no-split-table|任意|推定の結果のテキスト出力において、実行時間とイベントの値を別に出力するか否かを指定する。<br> - --split-table:上下別々に出力<br> - --no-split-table:別にせず、横に並べて出力|--split-table|
|--demangle, --no-demangle|任意|推定の結果の出力において、関数名がC++マングル名の場合にデマングルを実施するか否かを指定する。<br> - --demangle:デマングルを実施する<br> - --no-demangle:デマングルを実施しない|--demangle|

### 2.6.実行例

* 実行コマンド例  
  (推定するCPUのコア数を144で実行する例)
  ```bash
  $ python3 ./estimate/performance_estimate.py stream.exe_MPI_N1_P4_T18_20261125112015_02f91fcd-5716-4653-ba84-9a0454b2a361.json stream.exe_MPI_N2_P8_T18_20261125112129_dbb65c08-31f0-4762-8dac-abf6e3c8c9cf.json -e 144
  ```

  (推定するCPUのコア数を144、出力する関数の上限数を5、出力JSONファイル名を”estimate.json”とした例)
  ```bash
  $ python3 ./estimate/performance_estimate.py stream.exe_MPI_N1_P4_T18_20261125112015_02f91fcd-5716-4653-ba84-9a0454b2a361.json stream.exe_MPI_N2_P8_T18_20261125112129_dbb65c08-31f0-4762-8dac-abf6e3c8c9cf.json -e 144 -l 5 -o estimate.json
  ```

* 期待される結果  
  * 実行が完了すると、推定結果が記載されたファイルが出力される。出力ファイル名は「estimate_[YYYYmmddHHMMSS]\_[UUID].json」、「estimate_[YYYYmmddHHMMSS]_[UUID].txt」または「-o」、「-t」オプションで指定したファイル名が使用される。
  * 出力される関数は、コア数の多い方のJSONファイルが持つ関数を基準に出力する。
  * アムダール式での推定計算時に算出する「並列化率」の値が想定範囲外である場合、範囲内に収まるように調整処理を入れる。調整処理が入った関数はテキストでは` "Adjusted" `の列に` "*" `が出力され、JSONでは` "Adjusted" `のキーの値のフラグが` "true" `に設定される。
  * 「並列化率」の値が1度でも調整された場合、ワーニングメッセージを出力する。

推定結果のテキストの出力例を以下に示す。
  
  (出力例)
  ```text
                      |                    Measurement                    |        Estimated        | Adjusted |
  --------------------------------------------------------------------------------------------------------------
                      |    36 core time(sec)    |    72 core time(sec)    |   144 core time(sec)    |          |
  (ApplicationTotal)  |                    9.80 |                    9.54 |                    8.49 |          |
  main._omp_fn.4      |                    8.35 |                    6.31 |                    5.29 |          |
  _raw_spin_unlock_irq|                    0.01 |                    0.26 |                    0.26 |    *     |
  :
  (略)

                      |  72 core event                                                                    |
                      |------------------------------------------------------------------------------------
                      |       cycles       |    instructions    |      branches      |    cache-misses    |
  (ApplicationTotal)  |        27632359363 |         6009970556 |         1210102950 |          310729311 |
  main._omp_fn.4      |        27269317150 |         4877203370 |          946885213 |          310318150 |
  _raw_spin_unlock_irq|           99029150 |             242780 |               4863 |             377606 |
  :
  (略)

  ```

並列化率調整時のワーニングメッセージを以下に示す。

(出力例)
```
[WARNING] Some calculated parallelization rates (P) were adjusted to fit within the [0, 1] range. For details on these adjustments, please run the tool with the '-v' option.
```

## 3. トラブルシューティング
### 3.1. 性能情報取得ツールが実行できない
#### 3.1.1. perfコマンドに関するエラー

**エラーメッセージ例**:
```
perf: command not found
```
* **原因**: perfコマンドがシステムにインストールされていないか、パスが通っていません。
* **解決策**: linux-tools-commonパッケージがインストールされていることを確認してください。  

#### 3.1.2. numactlコマンドに関するエラー

**エラーメッセージ例**:
```
numactl: command not found
```
* **原因**: numactlコマンドがシステムにインストールされていないか、パスが通っていません。
* **解決策**: numactlパッケージがインストールされていることを確認してください。

#### 3.1.3. lscpuコマンドに関するエラー

**エラーメッセージ例**:
```
lscpu: command not found
```
* **原因**: lscpuコマンドがシステムにインストールされていないか、パスが通っていません。
* **解決策**: util-linuxパッケージがインストールされていることを確認してください。 

#### 3.1.4. uuidgenコマンドに関するエラー

**エラーメッセージ例**:
```
uuidgen: command not found
```
* **原因**: uuidgenコマンドがシステムにインストールされていないか、パスが通っていません。
* **解決策**: uuid-runtimeパッケージがインストールされていることを確認してください。

#### 3.1.5. アプリケーションの実行時間に関するエラー

**エラーメッセージ例**:
```
[ERROR] performance collect terminated.
[ERROR] because, ApplicationTime less than 5(sec)
```
* **原因**: run_appli.shによって整数秒で測定されたアプリケーションの純粋な実行時間が、デフォルトの閾値(5秒)以下だったため、性能測定が中止されました。短すぎる実行時間のアプリケーションは、性能測定の信頼性が低いと判断されます。
* **解決策**:
    - より計算量の多い入力データを使用するなどして、アプリケーションの実行時間を長くしてください。
    - または、環境変数THRESHOLD_SECONDSを設定して、閾値を変更してください(例: export THRESHOLD_SECONDS=1)。

#### 3.1.6. BINARY_NAMEが指定されていない、または見つからないエラー

**エラーメッセージ例**:
```
[ERROR] BINARY_NAME not define.
# または
[ERROR] "BINARY_NAME=./main" not found
[ERROR] Please check again
```
* **原因**: MPIモードでmpi_performance_collect.shを実行する際、BINARY_NAME環境変数が設定されていないか、mpirunが起動したプロセスリストの中に指定されたバイナリ名が見つかりませんでした。
* **解決策**:
    - export BINARY_NAME='[実際のバイナリ名]' の形式で、mpirunが実行するアプリケーションのバイナリ名を正確に設定してください。
    - run_wrapper.shがpsコマンドでプロセスを検索しているため、`ps -u $(id -un) -Lf`の出力で指定したバイナリ名が見つかるか確認してください。

#### 3.1.7. メモリバンド幅ネックに関する警告/エラー

**警告メッセージ例**:
```
[WARNING] The measured pattern is memory-bandwidth-bound. Please interpret the results with caution.
```
**エラーメッセージ例(MBW_WARN_AS_ERR=TRUEの場合)**:
```
[ERROR] Environment variable MBW_WARN_AS_ERR is set, and the measurement indicates that the workload is memory-bandwidth-bound.
[ERROR] Please reduce the number of threads to avoid the memory bandwidth bottleneck.
[ERROR] Execution will be terminated.
```
* **原因**: mem_band_check.shが、アプリケーションのメモリバンド幅がシステム理論値の閾値(デフォルト0.70)以上と判定しました。これは、メモリ転送が性能のボトルネックになっている可能性を示唆しています。
* **解決策**:
    - 警告の場合は、結果を確認し、メモリバンド幅がボトルネックである可能性を考慮して分析を進めてください。
    - エラーの場合は、OMP_NUM_THREADSを減らすなどして、メモリバンド幅の負荷を軽減できるか試してください。
    - 環境変数THRESHOLD_BW_RATIOを設定して、閾値を調整することも可能です(例: export THRESHOLD_BW_RATIO=0.80)。
    - MPIまたは非MPIの手動モードでは、環境変数MBW_WARN_AS_ERRをFALSEに設定することで、エラーではなく警告として処理を続行させることができます。非MPIの自動モードでは、スレッド数を減らしてチェックを繰り返します。

#### 3.1.8. 区間指定機能に関するエラー
本機能を利用したアプリケーションを実行した際、以下のエラーが出力される場合があります。

##### 3.1.8.1. 制御ファイルの設定・オープンに失敗した場合
**メッセージ例**:
```
[ERROR] CE_PERF_CTL_FILE is not set. Please set CE_PERF_CTL_FILE to the path of the control file before running this tool.
または
[ERROR] Failed to open perf control file '[FILE_PATH]': [err_str]
```
*   **原因**: 環境変数CE_REGION_MODEをTRUEに設定したが、制御ファイルパスが正しく設定されていない、またはファイルへのアクセス権限がないため。
*   **解決策**: 環境変数が正しく設定されているか、および指定したパスに書き込み権限があるか確認してください。

##### 3.1.8.2. APIの呼び出し順に関するエラー
**メッセージ例**:
```
[ERROR] ce_perf_ctl_enable called before ce_perf_ctl_init.
または
[ERROR] ce_perf_ctl_disable called before ce_perf_ctl_init.
```
*   **原因**: アプリケーション内で `ce_perf_ctl_init` を呼び出す前に `ce_perf_ctl_enable` または `ce_perf_ctl_disable` を呼び出したため。
*   **解決策**: プログラム開始直後に必ず `ce_perf_ctl_init` を呼び出すようにコードを修正してください。

##### 3.1.8.3. 制御ファイルへの書き込みに失敗した場合
**メッセージ例**:
```
[ERROR] Failed to write "enable" to control file: [err_str]
または
[ERROR] Failed to write "disable" to control file: [err_str]
```
*   **原因**: 制御ファイルへの書き込み中にシステムエラーが発生したため。
*   **解決策**: ディスク容量やファイルシステムのステータスを確認してください。

#### 3.1.9. MPI実行環境に関するエラー

**エラーメッセージ例**:
```
[ERROR] failed to obtain environment variables (OMPI_COMM_WORLD_SIZE, PMI_SIZE) from MPI rank 0.
# または
[ERROR] failed to obtain environment variables (OMPI_COMM_WORLD_LOCAL_SIZE, MPI_LOCALNRANKS) from MPI rank 0.
```
* **原因**: MPI rank 0の環境変数からOMPI_COMM_WORLD_SIZEや、PMI_SIZEなどを取得できませんでした。
* **解決策**: MPI実行環境がOpen MPIまたはMPICH(Intel MPI)を提供しているか確認してください。

### 3.2. 性能推定ツールが実行できない
#### 3.2.1. Pythonコマンドに関するエラー

**エラーメッセージ例**:
```
python3: command not found
```
* **原因**: python3コマンドがシステムにインストールされていないか、パスが通っていません。
* **解決策**: Python 3.8以降がインストールされていることを確認してください。

#### 3.2.2. C++関数名がデマングルされない

* **現象**: 性能推定ツールのテキスト出力で、C++の関数名が`_Z...`のようなマングルされた形式で表示され、人間が読みづらいものとなっている。
* **原因**: 性能推定ツールは、C++のマングル名をデマングルするためにc++filtコマンドを使用しますが、このコマンドがシステムにインストールされていないか、パスが通っていない場合、デマングル処理は行われず、元のマングル名がそのまま表示されます。この際、ツールからは特にエラーメッセージは出力されません。
* **解決策**: binutilsパッケージがインストールされていることを確認してください。

#### 3.2.3. 推定元の2つのコア数が同じ

**エラーメッセージ例**:
```
[ERROR] The two input files have the same number of cores.
[ERROR] Check the JSON files.
```
* **原因**: JSONファイルから取得した推定元の2つのコア数の値が同じです。
* **解決策**: JSONファイルを確認して、2つのコア数が異なるようにJSONファイルをツールに渡してください。

---

## 付録：区間指定機能の利用手順

#### 1. 利用の流れ
本機能を利用して特定の処理区間を計測する手順は以下の通りです。

1. **コード修正**<br>
   - 以下の順序で、計測を制御する関数(またはサブルーチン)をソースコードに挿入する。
   **① 初期化**: `ce_perf_ctl_init()` をアプリケーション開始直後に挿入  
   **② 計測開始**: `ce_perf_ctl_enable()` を計測したい処理の直前に挿入  
   **③ 計測停止**: `ce_perf_ctl_disable()` を計測したい処理の直後に挿入  
   **④ 終了処理**: `ce_perf_ctl_finalize()` をアプリケーション終了直前に挿入
2. **ビルド**:
   - GCCコンパイラを用いてライブラリを生成し、アプリケーションにリンクしてバイナリを作成する。
3. **実行**:
   - 環境変数 `CE_REGION_MODE=TRUE` を設定して本ツールを起動する。  

	【注意】  
  区間指定モードでは、環境変数CE_PERF_CTL_FILEで指定したパスが既に存在する場合、削除せずエラー終了します。
  存在しないパスを指定してください。未指定の場合は、カレントディレクトリのperf_ctlが対象です。

#### 2. コードの修正方法(関数の挿入箇所)
利用する言語およびMPIの利用有無に応じて、以下の通りに関数を挿入してください。

##### 2.1. Fortran の場合
`ce_region_measurement_mod` モジュールを `use` して呼び出します。

**【非MPIプログラムの使用例】**
```fortran
program sample
  use ce_region_measurement_mod
  implicit none
  integer, parameter :: N = 100
  integer :: i

  call ce_perf_ctl_init()
  call ce_perf_ctl_enable()  ! 計測を開始する
  do i = 1, N
    ! 計測したい処理
  end do
  call ce_perf_ctl_disable() ! 計測を終了する
  call ce_perf_ctl_finalize()
end program sample
```
**【MPIプログラムの使用例】**  
・`ce_perf_ctl_init` / `ce_perf_ctl_enable` / `ce_perf_ctl_disable` / `ce_perf_ctl_finalize` は、いずれも `MPI_INIT` 後・`MPI_FINALIZE` 前にマスタプロセス(ランク0)のみで呼び出す必要があります。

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
  if (myrank == 0) call ce_perf_ctl_enable()  ! マスタプロセスのみ計測を開始
  do i = 1, N
    ! 計測したい処理
  end do
  if (myrank == 0) call ce_perf_ctl_disable() ! マスタプロセスのみ計測を終了
  if (myrank == 0) call ce_perf_ctl_finalize()
  call MPI_FINALIZE(ierr)
end program sample
```

##### 2.2. C / C++ の場合
以下のコードは抜粋であり、コンパイルするにはアプリケーションの残りの部分が必要です。

`ce_region_measurement.h` をインクルードして呼び出します。

**【非MPIプログラムの使用例】**
```c
#include "ce_region_measurement.h"
/* ... */
void sample() {
    ce_perf_ctl_init();
    ce_perf_ctl_enable();  // 計測を開始する
    for (int i = 0; i < N; i++) {
        // 計測したい処理
    }
    ce_perf_ctl_disable(); // 計測を終了する
    ce_perf_ctl_finalize();
}
```
**【MPIプログラムの使用例】**  
・`ce_perf_ctl_init` / `ce_perf_ctl_enable` / `ce_perf_ctl_disable` / `ce_perf_ctl_finalize` は、いずれも `MPI_Init` 後・`MPI_Finalize` 前にマスタプロセス(ランク0)のみで呼び出す必要があります。

```c
#include <mpi.h>
#include "ce_region_measurement.h"
/* ... */
int main(int argc, char **argv) {
    int myrank;
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &myrank);
    if (myrank == 0) ce_perf_ctl_init();
    if (myrank == 0) ce_perf_ctl_enable();  // マスタプロセスのみ計測を開始
    for (int i = 0; i < N; i++) {
        // 計測したい処理
    }
    if (myrank == 0) ce_perf_ctl_disable(); // マスタプロセスのみ計測を終了
    if (myrank == 0) ce_perf_ctl_finalize();
    MPI_Finalize();
    return 0;
}
```

#### 3. ビルド手順
 1. ライブラリの作成
 2. コンパイル

##### 3.1. ライブラリの作成
GCCコンパイラを用いて、区間指定機能のライブラリを生成します。提供される `Makefile` を環境に合わせて修正し、以下の手順で実行してください。

* ビルドの実行
  ```bash
  $ make
  ```
	実行後、`CPU-Estimator` 配下に以下のファイルが生成されます。
	- `build/lib/libce_region_measurement.a` (静的ライブラリ)
	- `build/obj/` (オブジェクトファイル)

* インストール(配置)
生成したライブラリとヘッダーファイルを、任意のディレクトリへコピーします。
  ```bash
  # インストール先を環境変数に設定(例)
  export INSTALL_PATH=/path/to/install

  $ make install prefix=${INSTALL_PATH}
  ```
  - prefix を指定した場合：`${INSTALL_PATH}` 配下に `lib/` と `include/` が作成されます。
  - prefix を未指定の場合：デフォルトで `~/local/` 配下に `lib/` と `include/` が作成されます。

##### 3.2 コンパイル
- **C / C++ の場合**  
  ヘッダーファイルがあるディレクトリを `-I` で指定し、生成したライブラリをリンクします。
  ```bash
  $ gcc -I${INSTALL_PATH}/include -o app main.c -L${INSTALL_PATH}/lib -lce_region_measurement
  ```
  ※ `-L` でライブラリファイルを配置したディレクトリを指定してください。

- **Fortran の場合**  
  以下のステップでコンパイルおよびリンクを行ってください。

  **1. モジュールファイルの生成**  
  まず、提供されたラッパーファイルをコンパイルして `.mod` ファイルを生成します。
  ```bash
  $ gfortran -c ${INSTALL_PATH}/include/ce_region_measurement.f90
  ```
  ※ カレントディレクトリに `.mod` ファイル(および `.o` ファイル)が生成されます。

  **2. メインプログラムのコンパイルとリンク**  
  モジュールを参照し、ライブラリをリンクしてバイナリを作成します。
  ```bash
  $ gfortran -I. -o app main.f90 -L${INSTALL_PATH}/lib -lce_region_measurement
  ```
  ※ `-I.` を指定することで、カレントディレクトリにある `.mod` ファイルを参照します。

#### 4. 実行手順
ビルドしたバイナリを用いて、区間指定モードを有効にして本ツールを実行します。
```bash
$ CE_REGION_MODE=TRUE ./collect/performance_collect.sh <ビルドしたバイナリ>
```
