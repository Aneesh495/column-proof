"""The native checker must not report success when its input ends mid-record."""
import subprocess
import unittest

CHECKER = ['build/columnproof-check', '22', '30000']

# Isolate input framing from the already independently tested search budget.
# 1212121 is a terminal first-player vertical win at ply 7 (score 36).
# 121212 is the corresponding immediate win, requiring only the tactical check.
WIN = '1212121'
NEXT_WIN = '121212'


def check(payload):
    return subprocess.run(CHECKER, input=payload, text=True, capture_output=True, timeout=120)


class CheckerInput(unittest.TestCase):
    def test_complete_records_still_succeed(self):
        cases = (
            ('', []), ('\n', []), (f'{WIN} 36\n', ['1']),
            (f'{WIN} 36', ['1']),
            (f'{WIN} 36\n{WIN} 37\n', ['1', '0']),
            (f'{NEXT_WIN} 36\n{NEXT_WIN} 37\n', ['1', '0']),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                result = check(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([line.split()[0] for line in result.stdout.splitlines()], expected)

    def test_truncated_or_trailing_records_are_rejected(self):
        for payload in (f'{WIN} 36\nzz\n', f'{WIN} 36\n{WIN}\n',
                        f'{WIN} 36 extra\n', f'{WIN} 36\n{WIN} '):
            with self.subTest(payload=payload):
                result = check(payload)
                self.assertEqual(result.returncode, 2)
                self.assertIn('incomplete record', result.stderr)
                self.assertEqual([line.split()[0] for line in result.stdout.splitlines()], ['1'])


if __name__ == '__main__':
    unittest.main()
