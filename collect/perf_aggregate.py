# perf_aggregate.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import argparse
import json
from enum import IntEnum

# perf report結果のイベント名の並び
class EVENT_NAME_LINE(IntEnum):
    EVENT_NAME = 5

# perf report結果の列の並び
class PERF_COL(IntEnum):
    OVERHEAD = 0
    SAMPLES  = 1
    PERIOD   = 2
    COMMAND  = 3
    DSO      = 4
    KERNEL   = 5
    SYMBOL   = 6

# 辞書に持たせる特別なkey名
class CONSTANT_KEY():
    APPLICATION = '(ApplicationTotal)'
    NONE = '(NONE)'
    SAMPLING_FREQ = 'SamplingFrequency'
    EXE_CONFIG = 'mpi_exec_config'
    CORES = 'cores'
    NODES = 'nodes'
    PROCS = 'procs'
    THREADS_PER_PROC = 'threads_per_proc'
    MPI_RANK_INFO = 'mpi_rank_info'
    HOST_NAME = 'host_name'
    RANK_ID = 'mpi_rank_id'
    FUNCTION_INFO = 'function_info'
# perf report出力の文字列
class PERF_STRING():
    SAMPLES = 'samples'
    PERIOD = 'period'
# perf recordが一度に採取できるイベント数
PERF_RECORD_EVENT_NUM = 4

def aggregate(file_list):
    """
    入力のファイルに対し、集計を行い、辞書情報を生成する。
    {
      "関数名":{  "イベント名":{ SAMPLES:xxx, PERIOD:xxx }, , ... },
      "関数名":{  "イベント名":{ SAMPLES:xxx, PERIOD:xxx }, , ... },
      ...
    }

    このような辞書を生成する。
        key   : (string) "関数名"
        value : (dict)   "イベント名":{ SAMPLES:xxx, PERIOD:xxx }

        valueにはまた辞書をもたせ、Samplesの値とPeriodの値を設定したキーを持つ

    特別な関数名
      ・"(ApplicationTotal)" : このキーは実行して測定したアプリケーション全体の
                          情報(実行時間やイベント情報)をもつ
    """
    ret_dict = { CONSTANT_KEY.APPLICATION:[] }
    event_id = 0
    for file_num, fname in enumerate(file_list):
        with open(fname, 'r') as f:
            while True:
                found_flag = False
                for line in f:
                    if 'of event ' in line:
                        found_flag = True
                        break
                if not found_flag:
                    # ファイルのEOFに達した
                    break
                l = line.split()
                idx = l[EVENT_NAME_LINE.EVENT_NAME].find(':')
                event_name = l[EVENT_NAME_LINE.EVENT_NAME][1:idx]
                ret_dict[CONSTANT_KEY.APPLICATION].append(
                    {
                        event_name:{
                            PERF_STRING.SAMPLES:0,
                            PERF_STRING.PERIOD:0
                        }
                    }
                )

                # 不要な行をスキップ
                for _ in range(5):
                    f.readline()

                event_functions = {}
                for line in f:
                    if line == '\n':
                        break
                    l = line.split()
                    func_name = l[PERF_COL.SYMBOL]
                    if func_name not in ret_dict:
                        ret_dict[func_name] = []
                        for _ in range(file_num * PERF_RECORD_EVENT_NUM):
                            ret_dict[func_name].append(
                                {
                                    CONSTANT_KEY.NONE: {
                                        PERF_STRING.SAMPLES:0,
                                        PERF_STRING.PERIOD:0
                                    }
                                }
                            )

                    samples = int(l[PERF_COL.SAMPLES])
                    period = int(l[PERF_COL.PERIOD])
                    if func_name not in event_functions:
                        event_functions[func_name] = {
                            PERF_STRING.SAMPLES: 0,
                            PERF_STRING.PERIOD: 0
                        }
                        ret_dict[func_name].append({event_name: event_functions[func_name]})
                    event_functions[func_name][PERF_STRING.SAMPLES] += samples
                    event_functions[func_name][PERF_STRING.PERIOD] += period
                    appli_event = ret_dict[CONSTANT_KEY.APPLICATION][event_id][event_name]
                    appli_event[PERF_STRING.SAMPLES] += samples
                    appli_event[PERF_STRING.PERIOD] += period
                event_id += 1
        # ファイルごとに辞書の情報をチェック
        # 各関数のvalueが持つ辞書の要素数は必ずPERF_RECORD_EVENT_NUMの倍数に
        # なるように調整する。(推定ツール側で、何回recordが実行されたか判断するため)
        # 具体的に、PERF_RECORD_EVENT_NUMの倍数になるように空きには"(NONE)",0,0
        # の情報で埋める。辞書は同じ名前のキーを複数持てないため、NONEにidを
        # 付与したものを必要分追加する。
        for func_name in ret_dict:
            leng = len(ret_dict[func_name])
            remain = leng % PERF_RECORD_EVENT_NUM
            if remain == 0 and ((file_num+1)*PERF_RECORD_EVENT_NUM) == leng:
                continue
            for _ in range(PERF_RECORD_EVENT_NUM - remain):
                ret_dict[func_name].append(
                    {
                        CONSTANT_KEY.NONE: {
                            PERF_STRING.SAMPLES:0,
                            PERF_STRING.PERIOD:0
                        }
                    }
                )
    return ret_dict

def get_appli_name(fname):
    """
    perf report結果のCommand列の名前を取得する

    # Overhead       Samples        Period  Command
      ........  ............  ............  ..............

        27.45%           222    6031304499  stream.gcc.out
    """
    with open(fname, 'r') as f:
        for line in f:
            if 'Overhead       Samples        Period  Command' in line:
                break
        f.readline()
        f.readline()
        line = f.readline()
        appli_name = line.split()[PERF_COL.COMMAND]
    return appli_name

def make_aggregate_file(args, appli_name, aggregate_info):

    if args.mode == 'MPI':
        # jsonファイル名 = "アプリ名"_"モード"_N"ノード数"_P"プロセス数"_T"スレッド数"_"日時"_"UUID".json
        jsonfile = (
            f'{appli_name}_{args.mode}_'
            f'N{args.nodes}_P{args.procs}_T{args.threads_per_proc}_'
            f'{args.tmp_date_uuid}.json'
        )
        # 出力JSONファイルのデータ構造を作成する
        json_data = {
            CONSTANT_KEY.SAMPLING_FREQ:int(args.sampling_freq),
            CONSTANT_KEY.CORES:int(args.cores),
            CONSTANT_KEY.EXE_CONFIG: {
                CONSTANT_KEY.NODES:int(args.nodes),
                CONSTANT_KEY.PROCS:int(args.procs),
                CONSTANT_KEY.THREADS_PER_PROC:int(args.threads_per_proc),
            },
            CONSTANT_KEY.MPI_RANK_INFO: {
                CONSTANT_KEY.HOST_NAME:args.host_name,
                CONSTANT_KEY.RANK_ID:int(args.rank_id),
            },
            CONSTANT_KEY.FUNCTION_INFO:aggregate_info
        }
    else:
        # jsonファイル名 = "アプリ名"_"モード"_T"スレッド数"_"日時"_"UUID".json
        jsonfile = f'{appli_name}_{args.mode}_T{args.cores}_{args.tmp_date_uuid}.json'
        # 出力JSONファイルのデータ構造を作成する
        json_data = {
            CONSTANT_KEY.SAMPLING_FREQ:int(args.sampling_freq),
            CONSTANT_KEY.CORES:int(args.cores),
            CONSTANT_KEY.FUNCTION_INFO:aggregate_info
        }

    # データをファイルに書き込む
    with open(jsonfile, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, indent=2)

def main():
    parser = argparse.ArgumentParser(description='perf report集計とJSON出力')
    parser.add_argument('--mode', type=str, required=True,
                        help='MPIかNOMPIか')
    parser.add_argument('--cores', type=str, required=True,
                        help='測定したコア数')
    parser.add_argument('--report-files', type=str, nargs='+', required=True,
                        help='測定したreportファイル')
    parser.add_argument('--tmp-date-uuid', type=str, required=True,
                        help='出力するファイル名に使用する日時文字列+UUID')
    parser.add_argument('--sampling-freq', type=str, required=True,
                        help='サンプリング周波数')
    parser.add_argument('--nodes', type=str, default=None,
                        help='ノード数')
    parser.add_argument('--procs', type=str, default=None,
                        help='プロセス数')
    parser.add_argument('--threads-per-proc', type=str, default=None,
                        help='1プロセスあたりのスレッド数')
    parser.add_argument('--host-name', type=str, default=None,
                        help='実行ノード名')
    parser.add_argument('--rank-id', type=str, default=None,
                        help='MPI rank番号')
    args = parser.parse_args()

    # データの集計と整理
    aggregate_info = aggregate(args.report_files)

    # JSONファイル名のために必要な情報を取得する
    appli_name = get_appli_name(args.report_files[0])

    # 集計したデータを指定されたフォーマットで出力
    make_aggregate_file(
        args,
        appli_name,
        aggregate_info,
    )

if __name__ == '__main__':
    main()

