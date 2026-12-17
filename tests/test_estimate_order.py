# test_estimate_order.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / 'tests'
ESTIMATE = ROOT / 'estimate' / 'performance_estimate.py'


class EstimateOrderTest(unittest.TestCase):
    def run_estimate(self, input_file, low_file, output_file, text_file, limit=None):
        command = [
            sys.executable, str(ESTIMATE), str(input_file), str(low_file),
            '-e', '144', '--no-demangle',
            '-o', str(output_file), '-t', str(text_file),
        ]
        if limit is not None:
            command.extend(['-l', str(limit)])
        subprocess.run(command, check=True, capture_output=True, text=True)
        return json.loads(output_file.read_text()), text_file.read_text()

    def test_application_total_can_appear_anywhere(self):
        high = json.loads((TESTS / 'input_data1_for_test_estimate.json').read_text())
        low_file = TESTS / 'input_data2_for_test_estimate.json'
        functions = high['function_info']
        application = functions['(ApplicationTotal)']
        others = [(name, value) for name, value in functions.items()
                  if name != '(ApplicationTotal)']

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            results = []
            total_lines = []
            for position in (0, len(others) // 2, len(others)):
                ordered = others.copy()
                ordered.insert(position, ('(ApplicationTotal)', application))
                high['function_info'] = dict(ordered)
                input_file = temp / 'high.json'
                output_file = temp / 'output.json'
                text_file = temp / 'output.txt'
                input_file.write_text(json.dumps(high))
                result, text = self.run_estimate(input_file, low_file, output_file, text_file)
                results.append(result)
                total_lines.append(next(line for line in text.splitlines()
                                        if line.startswith('(ApplicationTotal)')))

        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])
        self.assertEqual(total_lines[0], total_lines[1])
        self.assertEqual(total_lines[0], total_lines[2])

    def test_limit_counts_functions_independently_of_total_position(self):
        high = json.loads((TESTS / 'input_data1_for_test_estimate.json').read_text())
        low_file = TESTS / 'input_data2_for_test_estimate.json'
        functions = high['function_info']
        application = functions['(ApplicationTotal)']
        others = [(name, value) for name, value in functions.items()
                  if name != '(ApplicationTotal)']

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            output_rows = []
            for position in (0, len(others) // 2, len(others)):
                ordered = others.copy()
                ordered.insert(position, ('(ApplicationTotal)', application))
                high['function_info'] = dict(ordered)
                input_file = temp / 'high.json'
                output_file = temp / 'output.json'
                text_file = temp / 'output.txt'
                input_file.write_text(json.dumps(high))
                _, text = self.run_estimate(input_file, low_file, output_file, text_file, limit=5)
                rows = text.splitlines()[3:]
                rows = rows[:rows.index('')]
                output_rows.append([row[:20].strip() for row in rows
                                    if row[:20].strip() != '(ApplicationTotal)'])

        self.assertEqual(output_rows[0], output_rows[1])
        self.assertEqual(output_rows[0], output_rows[2])
        self.assertEqual(len(output_rows[0]), 5)


if __name__ == '__main__':
    unittest.main()
