# performance_estimate.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import argparse
import itertools
import shutil
import subprocess
import sys
import json
import datetime
import uuid

from perf_estimate_common import err_msg, warn_msg
from perf_analysis import get_event_name_order, analysis, DICT_KEY_NAME, CONSTANT_KEY
from perf_estimate import compute_estimate

# C++マングル名をc++filtコマンドでデマングルする
class Demangler:
    def __init__(self, enabled):
        self.enabled = enabled
        self.executable = shutil.which('c++filt') if enabled else None
        self.process = None

    def __enter__(self):
        # 有効設定かつ c++filt が見つかっている場合のみ、ここでプロセスを起動
        if self.enabled and self.executable:
            self.process = subprocess.Popen(
                [self.executable],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )
        return self

    def demangle(self, mangled_name):
        # プロセスが起動していない場合は、受け取った名前をそのまま返す
        if not self.process or self.process.poll() is not None:
            return mangled_name

        try:
            self.process.stdin.write(mangled_name + '\n')
            self.process.stdin.flush()
            return self.process.stdout.readline().strip()
        except (IOError, BrokenPipeError):
            return mangled_name

    def __exit__(self, exc_type, exc_val, exc_tb):
        # プロセスが動いていれば終了処理を行う
        if self.process:
            if self.process.poll() is None:
                self.process.stdin.close()
                self.process.terminate()
                self.process.wait()
            self.process = None

# 出力JSON用辞書型データの作成と処理をまとめる
class ESTIMATE_JSON_DATA():
    # 出力JSONフォーマットに関する変数定義
    ARRAY_NAME = 'measured_info'
    SOURCE_CPU = 'source_cpu'
    ESTIMATED_CPU = 'estimate_cpu'
    HIGH_CORE = 'high_core'
    LOW_CORE = 'low_core'
    ESTIMATE_CORE = 'estimate_core'
    CORES = 'cores'
    FUNCTION_INFO = 'function_info'
    TIME = 'time'
    ADJUSTED = 'Adjusted'
    PERIOD = 'period'
    SOURCE_CPU_NAME = 'Measurement'
    ESTIMATED_CPU_NAME = 'Estimated'

    def __init__(self):
        # JSONファイル出力用辞書型データの宣言
        self.estimate_dict_data = {}
        # "function_info"までのアクセス変数
        self.high_func_info = {}
        self.low_func_info = {}
        self.est_func_info = {}

    def input_func_time(self, func_name, high_time, low_time, est_time, estimate_adjust_flag=False):
        # 各コア実行時間を格納する関数
        func_time_dict_list = []

        for func_time in high_time, low_time:
            tmp_dict = {
                         self.TIME: round(func_time, 2)
                       }

            func_time_dict_list.append(tmp_dict)

        # 推定値と並列化率調整の結果を格納する
        tmp_dict = {
                     self.TIME: round(est_time, 2),
                     self.ADJUSTED: estimate_adjust_flag
                   }
        func_time_dict_list.append(tmp_dict)

        (self.high_func_info[func_name],
         self.low_func_info[func_name],
         self.est_func_info[func_name]) = func_time_dict_list

    def make_json_dict_data(self, high_core, low_core, estimate_core):
        # JSON出力用辞書型データの骨組み作成処理
        self.estimate_dict_data = {
            self.ARRAY_NAME:{
                self.SOURCE_CPU: self.SOURCE_CPU_NAME,
                self.ESTIMATED_CPU: self.ESTIMATED_CPU_NAME,
                self.HIGH_CORE: {
                    self.CORES: high_core,
                    self.FUNCTION_INFO: {}
                },
                self.LOW_CORE: {
                    self.CORES: low_core,
                    self.FUNCTION_INFO: {}
                },
                self.ESTIMATE_CORE: {
                    self.CORES: estimate_core,
                    self.FUNCTION_INFO: {}
                },
            }
        }

        # "function_info"までのアクセス処理
        core_info_tuple = (self.HIGH_CORE, self.LOW_CORE, self.ESTIMATE_CORE)

        access_dict_list = []
        for core_info in core_info_tuple:
            tmp_dict = (
                self.estimate_dict_data[self.ARRAY_NAME]
                                       [core_info]
                                       [self.FUNCTION_INFO]
            )
            access_dict_list.append(tmp_dict)

        self.high_func_info, self.low_func_info, self.est_func_info = access_dict_list

# 出力テキスト用リスト型データの作成と処理をまとめる
class ESTIMATE_TEXT_DATA():
    # 出力テキストフォーマットに関する変数定義
    FUNC_COL_WIDTH = 20
    TIME_COL_WIDTH = 25
    EVENT_COL_WIDTH = 20
    ADJUSTED_COL_WIDTH = 10
    SEPARATE_CHAR = '|'
    BORDER_CHAR = '-'
    SPACE_CHAR = ' '
    CORE_TIME_STR = ' core time(sec)'
    CORE_EVENT_STR = ' core event'
    SOURCE_CPU_NAME = 'Measurement'
    ESTIMATED_CPU_NAME = 'Estimated'
    ADJUSTED_STR = 'Adjusted'
    ADJUSTED_MARK = '*'

    def __init__(self):
        # テキストファイル出力用リストの宣言
        self.estimate_text_format = []
        self.highcore_event_lines = [ '' ]
        # リスト編集で用いる変数、フォーマットの定義
        # 関数並びはハイコア計測結果の並びを基礎とする
        self.prefix = f'{self.SPACE_CHAR:{self.FUNC_COL_WIDTH}}{self.SEPARATE_CHAR}'
        self.func_col_format = f'<{self.FUNC_COL_WIDTH}.{self.FUNC_COL_WIDTH}s'
        self.time_col_format = f'>{self.TIME_COL_WIDTH - 1}.2f'
        self.event_col_format = f'>{self.EVENT_COL_WIDTH - 1}'

    def write_func_time(self, time_val):
        # 各コアごとの実行時間出力処理
        return f'{time_val:{self.time_col_format}} {self.SEPARATE_CHAR}'

    def write_adjusted_mark(self, estimate_adjust_flag=False):
        # 推定計算時の調整判断表示処理
        if estimate_adjust_flag:
            return f'{self.ADJUSTED_MARK:^{self.ADJUSTED_COL_WIDTH}}{self.SEPARATE_CHAR}'
        else:
            return f'{self.SPACE_CHAR:{self.ADJUSTED_COL_WIDTH}}{self.SEPARATE_CHAR}'

    def func_col_setting(self, func_name):
        # 関数名出力処理
        return f'{func_name:{self.func_col_format}}{self.SEPARATE_CHAR}'

    def write_event_period(self, event_period):
        # Period値出力処理
        return f'{event_period:{self.event_col_format}} {self.SEPARATE_CHAR}'

    def split_header_event(self, header, header_event, split_table_opt):
        # テキストファイルヘッダの分割制御
        if split_table_opt:
            self.estimate_text_format.append(header)
            self.highcore_event_lines.append(self.prefix + header_event)
        else:
            self.estimate_text_format.append(header + header_event)

    def split_func_event(self, func_time, func_event, func_col, split_table_opt, list_number=-1):
        # 関数ごと実行時間、Period値の分割制御
        if list_number == -1:
            if split_table_opt:
                self.estimate_text_format.append(func_time)
                self.highcore_event_lines.append(func_col + func_event)
            else:
                self.estimate_text_format.append(func_time + func_event)
        else:
            if split_table_opt:
                # 実行時間情報とPeriod値の分割のために空白で1列用いている関係で+1をしている
                self.estimate_text_format[list_number] = func_time
                self.highcore_event_lines[list_number + 1] = (func_col + func_event)
            else:
                self.estimate_text_format[list_number] = (func_time + func_event)

    def make_text_format(self, high_core_num, low_core_num,
                         estimate_cores, event_name_order, split_table_opt):
        # header 1行目 CPU名
        header1 = (
            self.prefix
            + f'{self.SOURCE_CPU_NAME:^{self.TIME_COL_WIDTH*2+len(self.SEPARATE_CHAR)}}{self.SEPARATE_CHAR}'
            + f'{self.ESTIMATED_CPU_NAME:^{self.TIME_COL_WIDTH}}{self.SEPARATE_CHAR}'
            + f'{self.ADJUSTED_STR:^{self.ADJUSTED_COL_WIDTH}}{self.SEPARATE_CHAR}'
        )
        # イベント情報部
        entire_width = (
            self.EVENT_COL_WIDTH * len(event_name_order) - 2      # 前方2個空白
            + len(self.SEPARATE_CHAR) * (len(event_name_order)-1)
        )
        header1_event = (
            f'  {str(high_core_num)+self.CORE_EVENT_STR:<{entire_width}}{self.SEPARATE_CHAR}'
        )
        self.split_header_event(header1, header1_event, split_table_opt)

        # header 2行目 横区切り
        header2 = self.BORDER_CHAR * (
            self.FUNC_COL_WIDTH           # 関数名列の幅数
            + self.TIME_COL_WIDTH * 3     # 実行時間列の幅数
            + self.ADJUSTED_COL_WIDTH     # 調整マーク列の幅数
            + len(self.SEPARATE_CHAR) * 5 # 区切り文字数
        )
        # イベント情報部
        header2_event = self.BORDER_CHAR * (
            self.EVENT_COL_WIDTH * len(event_name_order)
            + len(self.SEPARATE_CHAR) * len(event_name_order)
        )
        self.split_header_event(header2, header2_event, split_table_opt)

        # header 3行目 各コア数の列タイトル
        def write_core_num(core_num):
            return f'{str(core_num)+self.CORE_TIME_STR:^{self.TIME_COL_WIDTH}}{self.SEPARATE_CHAR}'

        header3 = (
            self.prefix
            + write_core_num(low_core_num)
            + write_core_num(high_core_num)
            + write_core_num(estimate_cores)
            + f'{self.SPACE_CHAR:{self.ADJUSTED_COL_WIDTH}}{self.SEPARATE_CHAR}'
        )
        # イベント情報部
        header3_event = ''
        for event_name in event_name_order:
            ev = f'{event_name:^{self.EVENT_COL_WIDTH}}{self.SEPARATE_CHAR}'
            header3_event += ev
        self.split_header_event(header3, header3_event, split_table_opt)

def output_estimate_info(low_core_dict, high_core_dict, event_name_order, args):
    """
    入力されたJSONファイルの情報を出力する。

    Args:
        low_core_dict (dict) : ローコア計測結果の辞書データ 
        high_core_dict (dict) : ハイコア計測結果の辞書データ
        event_name_order (tuple) : 出力するイベント情報の並び
        args (argparse.Namespace) : 入力オプション解析結果
    """

    # 辞書情報からコア数を抽出する関数
    def get_core_num(dict_info):
        return dict_info[DICT_KEY_NAME.CORES]

    low_core_num = get_core_num(low_core_dict)
    high_core_num = get_core_num(high_core_dict)

    # JSONファイル作成用の辞書型データ作成
    output_est_json = ESTIMATE_JSON_DATA()
    output_est_json.make_json_dict_data(high_core_num, low_core_num,
                                        args.estimate_cores)

    # テキストファイル作成用のリスト型データ作成
    output_est_txt = ESTIMATE_TEXT_DATA()
    output_est_txt.make_text_format(high_core_num, low_core_num,
                                    args.estimate_cores, event_name_order,
                                    args.split_table_opt)

    # 辞書情報からPeriod値を抽出する関数
    def get_period_num(dict_info, func, event_name, event_count):
        target_dict = dict_info[DICT_KEY_NAME.FUNC_INFO]
        period = DICT_KEY_NAME.PERIOD
        # ハイコアにはある関数名でもローコアは存在しない可能性があるため、
        # 関数名のキーが存在するかチェックする
        count = 1
        ret = 0
        if func in target_dict:
            for event_dict in target_dict[func]:
                if event_name in event_dict:
                    if count == event_count:
                        ret = event_dict[event_name][period]
                        break
                    else:
                        count += 1
        return ret

    # 辞書情報から実行時間を抽出する関数
    def get_func_time(dict_info, func):
        target_dict = dict_info[DICT_KEY_NAME.FUNC_INFO]
        cycles = DICT_KEY_NAME.CYCLES
        samples = DICT_KEY_NAME.SAMPLES
        sampling_freq = DICT_KEY_NAME.SAMPLING_FREQ
        # ハイコアにはある関数名でもローコアには存在しない可能性があるため、
        # 関数名のキーが存在するかチェックする
        ret = 0
        if func in target_dict:
            for event_dict in target_dict[func]:
                if cycles in event_dict:
                    ret = event_dict[cycles][samples] / dict_info[sampling_freq]
                    break
        return ret

    # 調整が行われたかを検知する変数
    adjust_message_flag = False
    application_est_time = 0
    output_function_count = 0

    with Demangler(enabled=args.demangle_opt) as d:
        for func in high_core_dict[DICT_KEY_NAME.FUNC_INFO]:
            # 関数名がマングル名の可能性があるため、関数名をデマングル関数に渡す。
            # マングル名の関数名のみ、デマングルされる。
            # オプションでデマングル無効や、何かしらのエラーなどは関数先で判定。
            func_name = d.demangle(func)

            # イベント情報部
            # テキストファイル作成用一時変数
            func_event = ''
            # JSONファイル作成用一時変数
            event_name_dict = {}
            output_high_period_list = []
            for event_name in event_name_order:
                if event_name not in event_name_dict:
                    event_name_dict[event_name] = 1
                else:
                    event_name_dict[event_name] += 1
                event_period = get_period_num(high_core_dict, func,
                                              event_name, event_name_dict[event_name])
                # テキスト用Period値リスト作成処理
                ev = output_est_txt.write_event_period(event_period)
                func_event += ev

                # JSON用Period値リスト作成処理
                output_high_period_list.append({event_name: event_period})

            # ハイ/ローコアの辞書情報から実行時間を抽出し、推定値を計算する
            low_core_time = get_func_time(low_core_dict, func)
            high_core_time = get_func_time(high_core_dict, func)

            # 関数名が(ApplicationTotal)であれば推定値計算を行わない
            # 各関数の推定値の合算処理の事前準備を行う
            if func_name == CONSTANT_KEY.APPLICATION:
                application_low_time = low_core_time
                application_high_time = high_core_time
                application_event = func_event
                application_text_list_number = len(output_est_txt.estimate_text_format)
                application_func_col = output_est_txt.func_col_setting(func_name)

                # JSONファイル用辞書型データ作成処理
                output_est_json.input_func_time(func_name, high_core_time,
                                                low_core_time, application_est_time)
                output_est_json.high_func_info[func_name][output_est_json.PERIOD] = output_high_period_list

                # テキストファイル用リスト型データ作成処理
                output_est_txt.split_func_event('', '', '', args.split_table_opt)

                continue

            if args.verbose:
                print(f'Verbose info, FunctionName: {func_name}')
            estimate_time, estimate_adjust_flag = compute_estimate(high_core_time, low_core_time,
                                                                   high_core_num, low_core_num,
                                                                   args.estimate_cores, args.verbose)

            application_est_time += estimate_time

            # 並列化率調整の有無を検知する
            if estimate_adjust_flag and not adjust_message_flag:
                adjust_message_flag = True

            # JSONファイル用辞書型データ作成処理
            output_est_json.input_func_time(func_name, high_core_time,
                                            low_core_time, estimate_time, estimate_adjust_flag)
            output_est_json.high_func_info[func_name][output_est_json.PERIOD] = output_high_period_list

            # テキストファイルに出力する関数の個数を制御する
            if args.limit == -1 or output_function_count < args.limit:
                # テキストファイル用リスト型データ作成処理
                func_col = output_est_txt.func_col_setting(func_name)
                func_time = (
                    func_col
                    + output_est_txt.write_func_time(low_core_time)
                    + output_est_txt.write_func_time(high_core_time)
                    + output_est_txt.write_func_time(estimate_time)
                    + output_est_txt.write_adjusted_mark(estimate_adjust_flag)
                )
                output_est_txt.split_func_event(func_time, func_event, func_col, args.split_table_opt)
                output_function_count += 1

        # (ApplicationTotal)の情報作成
        # JSONファイル更新
        (output_est_json.est_func_info[CONSTANT_KEY.APPLICATION]
                                      [output_est_json.TIME]) = round(application_est_time, 2)

        # テキストファイル更新
        func_time= (
            application_func_col
            + output_est_txt.write_func_time(application_low_time)
            + output_est_txt.write_func_time(application_high_time)
            + output_est_txt.write_func_time(application_est_time)
            + output_est_txt.write_adjusted_mark()
        )
        output_est_txt.split_func_event(func_time,
                                        application_event,
                                        application_func_col,
                                        args.split_table_opt,
                                        application_text_list_number)

        # (ApplicationTotal)の値の詳細表示を行う
        if args.verbose:
            print(f'Verbose info, FunctionName: {CONSTANT_KEY.APPLICATION}')
            print(f'    {CONSTANT_KEY.APPLICATION} is the sum of the "Estimate core time" values for each function.')
            print(f'    {CONSTANT_KEY.APPLICATION} = {round(application_est_time, 2)}')

    # 設定した文字列をファイルへ書き込む
    # ジェネレータ―で全要素に'\n'を付加して、f.writelines()で一度に書き込む
    # 各行をf.write()するのでは、多くのシステムコールにより処理が遅いため
    lines_iter = itertools.chain(output_est_txt.estimate_text_format,
                                 output_est_txt.highcore_event_lines)
    lines_gen = (line+'\n' for line in lines_iter)
    with open(args.text_output, 'w', encoding='utf-8') as f:
        f.writelines(lines_gen)

    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(output_est_json.estimate_dict_data, f, indent=2)

    # 並列化率に調整が行われた場合、その旨を出力する
    if adjust_message_flag:
        warn_msg(
            "Some calculated parallelization rates (P) were adjusted to fit within the [0, 1] range. "
            "For details on these adjustments, please run the tool with the '-v' option."
        )

def parse_args():
    # 実行時のYYYYmmddHHMMSS情報を取得する
    now_time = datetime.datetime.now()
    formatted_now_time = now_time.strftime("%Y%m%d%H%M%S")
    unique_file_number = uuid.uuid4()

    parser = argparse.ArgumentParser(
        description='JSONファイルの解析と推定の出力',
        formatter_class=argparse.RawTextHelpFormatter
    )

    def parse_check_positive_int(val):
        value_int = int(val)
        if value_int < 1:
            raise argparse.ArgumentTypeError(
                f'"{value_int}"は1以上の正の整数値を入力してください'
            )

        return value_int

    parser.add_argument(
        'input_json_file1',
        type=str,
        help='推定入力JSONファイル'
    )

    parser.add_argument(
        'input_json_file2',
        type=str,
        help='推定入力JSONファイル'
    )

    parser.add_argument(
        '-e',
        '--estimate-cores',
        type=parse_check_positive_int,
        required=True,
        help='必須オプション\n'
             '推定先のコア数'
    )

    parser.add_argument(
        '-l',
        '--limit',
        type=int,
        default=-1,
        help='出力する関数の個数\n'
             'デフォルトはすべての関数を出力'
    )

    parser.add_argument(
        '-o',
        '--output',
        type=str,
        default=f'estimate_{formatted_now_time}_{unique_file_number}.json',
        help='推定結果の出力先JSONファイル名\n'
             'デフォルトは estimate_{YYYYmmddHHMMSS}_{UUID}.json'
    )

    parser.add_argument(
        '-t',
        '--text-output',
        type=str,
        default=f'estimate_{formatted_now_time}_{unique_file_number}.txt',
        help='推定結果の出力先TEXTファイル名\n'
             'デフォルトは estimate_{YYYYmmddHHMMSS}_{UUID}.txt'
    )

    parser.add_argument(
        '-v',
        '--verbose',
        action='store_true',
        help='詳細モード\n'
             '計算過程を標準出力へ出力'
    )

    parser.add_argument(
        '--split-table',
        action='store_true',
        dest='split_table_opt',
        help='出力する表を分割\n'
             'イベント情報は下部へ出力\n'
             'デフォルトは無効'
    )
    parser.add_argument(
        '--no-split-table',
        action='store_false',
        dest='split_table_opt',
        help='--split-tableを無効'
    )
    parser.set_defaults(split_table_opt=True)

    parser.add_argument(
        '--demangle',
        action='store_true',
        dest='demangle_opt',
        help='関数名に対しデマングルを実施する\n'
             'デフォルトは実施する'
    )
    parser.add_argument(
        '--no-demangle',
        action='store_false',
        dest='demangle_opt',
        help='関数名に対しデマングルを実施しない'
    )
    parser.set_defaults(demangle_opt=True)

    return parser.parse_args()

def main():
    # オプション解析
    args = parse_args()

    # 結果ファイルの解析
    high_core_dict, low_core_dict = analysis(args.input_json_file1, args.input_json_file2)

    # 結果ファイルからイベント名の並びを取得
    event_name_order = get_event_name_order(high_core_dict)

    # 推定の出力
    output_estimate_info(
        low_core_dict,
        high_core_dict,
        event_name_order,
        args
    )

if __name__ == '__main__':
    main()
