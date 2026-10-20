from __future__ import annotations

import unittest

from babel.adapters.audio.windows.process_loopback import ProcessLoopbackError, check_hr


class ProcessLoopbackCaptureTests(unittest.TestCase):
    def test_hresult_keeps_operation_and_numeric_code_without_raw_exception(self) -> None:
        with self.assertRaises(ProcessLoopbackError) as raised:
            check_hr(-2147024891, "IAudioClient.Start")

        self.assertEqual(raised.exception.failure_stage, "start_capture")
        self.assertEqual(raised.exception.failure_code, 0x80070005)
        self.assertNotIn("private", str(raised.exception).lower())


if __name__ == "__main__":
    unittest.main()
