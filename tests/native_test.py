import json
import os
import tempfile
import subprocess
import unittest


class NativeBatch(unittest.TestCase):
    def test_windows_lines_draw_final_drop_win_and_oversized_last_record(self):
        draw = b'236621256412444324752137557547335667136117'
        last_drop_win = b'123735117464175645236642255424233367776115'
        raw = subprocess.check_output(['build/columnproof', 'batch', '--cache', '12', '--ms', '1000'],
                                      input=draw + b'\r\n' + last_drop_win + b'\r\n' + b'1' * 200,
                                      timeout=8)
        first, second, last = map(json.loads, raw.splitlines())
        self.assertEqual((first['wdl'], first['distance'], first['movescores']), ('draw', None, []))
        self.assertEqual((second['wdl'], second['distance'], second['movescores']), ('loss', 0, []))
        self.assertEqual(last['error'], 'history exceeds board capacity')

    @unittest.skipUnless(os.name == "posix", "directory descriptor requires POSIX")
    def test_batch_reports_input_read_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            fd = os.open(directory, os.O_RDONLY)
            try:
                for command in ("batch", "tactics-batch"):
                    with self.subTest(command=command):
                        result = subprocess.run(["build/columnproof", command], stdin=fd,
                                                capture_output=True, timeout=5)
                        self.assertEqual(result.returncode, 2)
                        self.assertIn(b"cannot read batch input", result.stderr)
                        self.assertEqual(result.stdout, b"")
            finally:
                os.close(fd)
