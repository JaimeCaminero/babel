from __future__ import annotations

import unittest

import numpy as np

from babel.application.asr_experiments import (
    AsrExperimentOptions,
    SignalDiagnostics,
    UtteranceAudioBuffer,
)


class AsrExperimentDiagnosticsTests(unittest.TestCase):
    def test_signal_diagnostics_reports_only_aggregates(self) -> None:
        diagnostic = SignalDiagnostics()
        pcm = np.array(
            [0, 32767, -32768, 16384, 8192, -8192, -32767, 32766], dtype=np.int16
        ).reshape(-1, 2)
        diagnostic.record_block("teams", pcm.tobytes(), channels=2, discontinuity=True)
        mono = np.array([0.0, 1.0, -1.0, 0.25], dtype=np.float32)
        diagnostic.record_downmix("teams", mono)
        diagnostic.record_gate_chunk("teams", below_gate=True, skipped_by_gate=True)
        diagnostic.record_gate_chunk("teams", below_gate=True, skipped_by_gate=False)
        diagnostic.record_pre_roll("teams", chunks=2, samples=5120)
        diagnostic.record_overrun("teams", dropped_blocks=3)

        summary = diagnostic.snapshot()["sources"]["teams"]

        self.assertEqual(summary["blocks"], 1)
        self.assertEqual(summary["discontinuities"], 1)
        self.assertEqual(summary["channel_count"], 2)
        self.assertEqual(summary["channel_clipped_samples"], [1, 1])
        self.assertAlmostEqual(summary["channel_peak"][0], 1.0)
        self.assertAlmostEqual(summary["downmix"]["rms"], float(np.sqrt(2.0625 / 4)))
        self.assertEqual(summary["downmix"]["clipped_samples"], 2)
        self.assertEqual(summary["chunks_below_gate"], 2)
        self.assertEqual(summary["chunks_omitted_by_gate"], 1)
        self.assertEqual(summary["pre_roll_chunks_submitted"], 2)
        self.assertEqual(summary["pre_roll_samples_submitted"], 5120)
        self.assertEqual(summary["overrun_blocks"], 3)
        self.assertNotIn("audio", summary)
        self.assertNotIn("transcript", summary)
        self.assertNotIn("pcm_s16le", summary)

    def test_diagnostics_are_empty_until_explicitly_used(self) -> None:
        options = AsrExperimentOptions()
        self.assertFalse(options.diagnose_signal)
        self.assertFalse(options.second_pass)
        self.assertEqual(SignalDiagnostics().snapshot(), {"sources": {}})

    def test_bounded_utterance_buffer_returns_samples_once_then_discards(self) -> None:
        buffer = UtteranceAudioBuffer(max_samples=5)
        first = np.array([0.1, 0.2, 0.3], dtype=np.float32)
        second = np.array([0.4, 0.5], dtype=np.float32)
        buffer.append(first)
        buffer.append(second)

        result = buffer.take()

        np.testing.assert_array_equal(result, np.array([0.1, 0.2, 0.3, 0.4, 0.5], dtype=np.float32))
        self.assertIsNone(buffer.take())
        self.assertEqual(buffer.sample_count, 0)
        self.assertFalse(buffer.overflowed)

    def test_bounded_utterance_buffer_discards_phrase_after_capacity_is_exceeded(self) -> None:
        buffer = UtteranceAudioBuffer(max_samples=4)
        buffer.append(np.ones(3, dtype=np.float32))
        buffer.append(np.ones(2, dtype=np.float32))

        self.assertTrue(buffer.overflowed)
        self.assertEqual(buffer.sample_count, 0)
        self.assertIsNone(buffer.take())


if __name__ == "__main__":
    unittest.main()
