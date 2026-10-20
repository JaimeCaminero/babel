from __future__ import annotations

import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import asr_experiments


class _FakeStream:
    def push(self, samples, sample_rate):
        return [SimpleNamespace(text="PRIVATE TRANSCRIPT", is_final=True)]

    def close(self):
        pass


class _FakeRecognizer:
    def open_stream(self, language):
        return _FakeStream()


class _FakeTranslator:
    def translate(self, text, direction):
        return "PRIVATE TRANSLATION"


class AsrExperimentRunnerTests(unittest.TestCase):
    def test_failed_tts_does_not_expose_command_payload_or_output(self) -> None:
        with (
            patch.object(asr_experiments.shutil, "which", return_value="powershell.exe"),
            patch.object(
                asr_experiments.subprocess,
                "run",
                side_effect=asr_experiments.subprocess.CalledProcessError(
                    1,
                    ["powershell.exe", "PRIVATE PHRASE"],
                    output="PRIVATE STDOUT",
                    stderr="PRIVATE STDERR",
                ),
            ),
        ):
            with self.assertRaises(RuntimeError) as raised:
                asr_experiments.synthesize_in_memory("en", "PRIVATE PHRASE")

        error_text = str(raised.exception)
        self.assertNotIn("PRIVATE", error_text)

    def test_streaming_row_contains_metrics_but_no_transcript_or_reference(self) -> None:
        phrase = asr_experiments.PHRASES[0]
        with patch.object(asr_experiments.time, "sleep"):
            row = asr_experiments._run_streaming(
                _FakeRecognizer(),
                phrase,
                asr_experiments.np.zeros(1, dtype=asr_experiments.np.float32),
                _FakeTranslator(),
            )

        serialized = json.dumps(row)
        self.assertNotIn("PRIVATE TRANSCRIPT", serialized)
        self.assertNotIn(phrase.reference, serialized)
        self.assertFalse(row["audio_queue_drops_evaluated"])
        self.assertIsNotNone(row["playback_to_streaming_final_model_only_ms"])
        self.assertNotIn("audio_blocks_dropped", row)


if __name__ == "__main__":
    unittest.main()
