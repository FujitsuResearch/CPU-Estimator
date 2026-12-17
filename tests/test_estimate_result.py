# test_estimate_result.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import pytest
import shutil
import filecmp
import subprocess
import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
estimate_program = os.path.join(current_dir, '..', 'estimate', 'performance_estimate.py')
input_file1 = os.path.join(current_dir, 'input_data1_for_test_estimate.json')
input_file2 = os.path.join(current_dir, 'input_data2_for_test_estimate.json')
master_json = os.path.join(current_dir, 'master_output_for_test_estimate.json')
master_txt = os.path.join(current_dir, 'master_output_for_test_estimate.txt')
output_json = 'estimate.json'
output_txt = 'estimate.txt'

@pytest.fixture(scope='module', autouse=True)
def setup_and_cleanup_output_file():
    # exec test
    yield
    # cleanup
    if os.path.exists(output_json):
        os.remove(output_json)
    if os.path.exists(output_txt):
        os.remove(output_txt)

def subprocess_error(err_type, command, return_code, except_msg=None):
    err_msg = f'Subprocess Error: {err_type}\n'
    err_msg += f'  Command: {" ".join(command)}\n'
    err_msg += f'  Exit Code: {return_code}\n'
    if except_msg:
        err_msg += f'  Details: {except_msg}\n'

    print(err_msg, file=sys.stderr)
    pytest.fail(err_msg)

def find_python_command():
    for cmd in [ 'python3', 'python' ]:
        cmd_path = shutil.which(cmd)
        if cmd_path:
            return cmd_path

    pytest.fail('python command not found.')

def test_estimate_result():
    command_list = [
        find_python_command(),
        estimate_program,
        input_file1,
        input_file2,
        '-e',
        '144',
        '-o',
        output_json,
        '-t',
        output_txt
    ]

    try:
        return_code = subprocess.call(command_list)
        if return_code != 0:
            subprocess_error('Command execution failed (non-zero exit code)', command_list, return_code)
    except Exception as e:
        subprocess_error('Unexpected error', command_list, return_code, except_msg=str(e))

    cmp_res = filecmp.cmp(master_json, output_json, shallow=False)
    assert cmp_res, f'Files "{output_json}" and "{master_json}" should be identical, but they differ.'

    cmp_res = filecmp.cmp(master_txt, output_txt, shallow=False)
    assert cmp_res, f'Files "{output_txt}" and "{master_txt}" should be identical, but they differ.'
