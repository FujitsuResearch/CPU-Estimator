# perf_analysis.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0
import sys
import json
from perf_estimate_common import err_msg

# 辞書に持たせる特別なkey名
class CONSTANT_KEY():
    APPLICATION = '(ApplicationTotal)'
    NONE = '(NONE)'

def get_event_name_order(input_json_dict):
    """
    イベント情報の並びを取得する。

    Args:
        input_json_dict (str) : 収集結果のJSONの辞書データ

    辞書データは各関数ごとにイベントの情報が格納されている。
    すべての関数で格納されているイベントが同じである保証はないので、
    ハイコア情報のアプリ全体である"(ApplicationTotal)"のイベントを基礎とする。
    このため、"(ApplicationTotal)"の格納イベントを取得する。

    {
      "xxx": yyy, 
      "(ApplicationTotal)":[
        {
          "cycles":{
            "samples":900,
            "period":29281256412
          }
        },
        {
          "instructions":{
            "samples":900,
            "period":29281256412
          }
        },
        {
          ...
        }
      ]
    }

    上記のように並んでいるため、(ApplicationTotal)の各要素の辞書情報に対し、
    キー名を取得し、イベント情報のリストを作成する。
    その中で、(NONE)は不要であるため削除したものを返却する。
    """

    # (ApplicationTotal)のリストを取得する
    application_list = input_json_dict[DICT_KEY_NAME.FUNC_INFO][CONSTANT_KEY.APPLICATION]

    # イベント名から(NONE)を削除する
    event_list = []
    for list_number in application_list:
        for event_name in list_number.keys():
            if event_name != CONSTANT_KEY.NONE:
                event_list.append(event_name)

    event_tuple = tuple(event_list)
    return event_tuple

class DICT_KEY_NAME():
    ARRAY_NAME = 'measured_info'
    SAMPLING_FREQ = 'SamplingFrequency'
    CORES = 'cores'
    MPI_EXEC_CONFIG = 'mpi_exec_config'
    FUNC_INFO = 'function_info'
    SAMPLES = 'samples'
    PERIOD = 'period'
    CYCLES = 'cycles'

def analysis(infofile1, infofile2):
    """
    入力されたJSONファイルの情報を解析する。

    Args:
        infofile (str) : 計測結果のJSONファイル名

    入力された辞書情報から、以下のように編集する。
    (イベント名)に(NONE)は含まれないようにする
    MPIプログラムの性能情報JSONを例としている
    非MPIプログラムの場合、以下から"mpi_exec_config"、"mpi_rank_info"を含まないものとなる
        {
          "SamplingFrequency":(サンプリング周波数),
          "cores":(コア数),
          "mpi_exec_config": {
            "nodes":(ノード数),
            "procs":(総プロセス数),
            "threads_per_proc":(1プロセスあたりのスレッド数)
          },
          "mpi_rank_info": {
            "host_name":(ノード名),
            "mpi_rank_id":(ランクID番号)
          },
          "function_info":{ 
            "(関数名)": [
              {
                "(イベント名)":{
                  "samples":(サンプル値),
                  "period":(period値)
                }
              },
                            {
                ...
              }
            ],
            "(関数名)": [
              {
                "(イベント名)":{
                  "samples":(サンプル値),
                  "period":(period値)
                }
              },
              {
                ...
              }
            ],
            ...
          }
        }
    """
    # 修正する辞書内使用変数設定
    array_name = DICT_KEY_NAME.ARRAY_NAME
    cores = DICT_KEY_NAME.CORES
    mpi_exec_config = DICT_KEY_NAME.MPI_EXEC_CONFIG
    func_info =  DICT_KEY_NAME.FUNC_INFO
    samples = DICT_KEY_NAME.SAMPLES
    period = DICT_KEY_NAME.PERIOD

    high_dict = {}
    low_dict = {}
    collect_dict1 = {}
    collect_dict2 = {}

    with open(infofile1, 'r') as f:
        collect_dict1 = json.load(f)
    with open(infofile2, 'r') as f:
        collect_dict2 = json.load(f)

    # 推定元のコア数が同じ場合はエラーとする
    if collect_dict1[cores] == collect_dict2[cores]:
        err_msg('The two input files have the same number of cores.')
        err_msg('Check the JSON files.')
        sys.exit(1)

    # イベント名から(NONE)を削除する
    function_list1 = collect_dict1[func_info].keys()
    function_dict1 = collect_dict1[func_info]
    function_list2 = collect_dict2[func_info].keys()
    function_dict2 = collect_dict2[func_info]
    remove_dict = {CONSTANT_KEY.NONE: {samples: 0, period: 0}}

    for func_name in function_list1:
        tmp_list = []
        for event_dict in function_dict1[func_name]:
            if event_dict != remove_dict:
                tmp_list.append(event_dict)
        function_dict1[func_name] = tmp_list

    for func_name in function_list2:
        tmp_list = []
        for event_dict in function_dict2[func_name]:
            if event_dict != remove_dict:
                tmp_list.append(event_dict)
        function_dict2[func_name] = tmp_list

    # コア数が同数の可能性もあるため、">="で比較する
    # 同数の場合はエラーケースとなるが、エラー処理は本関数の呼び元で行う
    if collect_dict1[cores] >= collect_dict2[cores]:
        high_dict = collect_dict1
        low_dict = collect_dict2
    else:
        high_dict = collect_dict2
        low_dict = collect_dict1

    # "コア数大"→"コア数小"の順で返す
    return high_dict, low_dict
