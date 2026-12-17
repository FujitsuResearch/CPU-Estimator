# test_perf_aggregate.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parent.parent / 'collect' / 'perf_aggregate.py'
spec = importlib.util.spec_from_file_location('perf_aggregate', MODULE_PATH)
perf_aggregate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(perf_aggregate)


def event_report(event, rows):
    header = f"# Samples: 10 of event '{event}:u'\n"
    return header + 'header\n' * 5 + ''.join(
        f"  1.00% {samples} {period} app {dso} [.] {symbol}\n"
        for samples, period, dso, symbol in rows
    ) + '\n'


class AggregateTest(unittest.TestCase):
    def test_same_symbol_is_summed_per_event_occurrence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            first = Path(temp_dir) / 'first.txt'
            second = Path(temp_dir) / 'second.txt'
            first.write_text(
                event_report('cycles', [(2, 20, 'a.so', 'same'),
                                        (3, 30, 'b.so', 'same'),
                                        (4, 40, 'a.so', 'other')])
                + event_report('instructions', [(1, 10, 'a.so', 'same')])
                + event_report('branches', [(1, 5, 'a.so', 'other')])
                + event_report('cache-misses', [(1, 6, 'a.so', 'other')])
            )
            second.write_text(event_report('cycles', [(7, 70, 'a.so', 'same'),
                                                       (8, 80, 'b.so', 'same')]))
            result = perf_aggregate.aggregate([first, second])

        same = result['same']
        self.assertEqual(same[0], {'cycles': {'samples': 5, 'period': 50}})
        self.assertEqual(same[1], {'instructions': {'samples': 1, 'period': 10}})
        self.assertEqual(same[4], {'cycles': {'samples': 15, 'period': 150}})
        self.assertEqual(len(same), 8)
        total = result['(ApplicationTotal)']
        self.assertEqual(total[0], {'cycles': {'samples': 9, 'period': 90}})
        self.assertEqual(total[4], {'cycles': {'samples': 15, 'period': 150}})


if __name__ == '__main__':
    unittest.main()
