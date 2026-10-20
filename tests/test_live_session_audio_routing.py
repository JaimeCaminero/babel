from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import time
import unittest
from threading import Event, Thread
from unittest.mock import patch

import numpy as np

from babel.adapters.audio.windows.wasapi_microphone import AudioBlock, InputDevice
from babel.application.live_microphone import AudioBlockQueue, LiveMicrophoneSession, SessionEvent
from babel.domain.types import AudioSource, TranslationDirection


@dataclass
class _Result:
    text: str
    is_final: bool
    audio_processed: float = 0.16


class _Stream:
    def __init__(self) -> None:
        self.calls = 0
        self.closed = False
        self.pushed = Event()

    def push(self, samples: np.ndarray, sample_rate: int = 16000) -> list[_Result]:
        self.calls += 1
        self.pushed.set()
        self.assert_input(samples, sample_rate)
        if self.calls == 1:
            return [_Result("hello", False)]
        if self.calls == 2:
            return [_Result("hello there", False)]
        if self.calls == 3:
            return [_Result("hello there", True)]
        return []

    @staticmethod
    def assert_input(samples: np.ndarray, sample_rate: int) -> None:
        assert samples.dtype == np.float32
        assert sample_rate == 16000

    def close(self) -> None:
        self.closed = True


class _Recognizer:
    def __init__(self) -> None:
        self.languages: list[str] = []
        self.streams: list[_Stream] = []

    def open_stream(self, language_code: str) -> _Stream:
        self.languages.append(language_code)
        stream = _Stream()
        self.streams.append(stream)
        return stream

    def close(self) -> None:
        pass


class _FailingStream(_Stream):
    def push(self, samples: np.ndarray, sample_rate: int = 16000) -> list[_Result]:
        raise RuntimeError("private native diagnostic must not reach the UI")


class _FailingRecognizer(_Recognizer):
    def open_stream(self, language_code: str) -> _FailingStream:
        self.languages.append(language_code)
        stream = _FailingStream()
        self.streams.append(stream)
        return stream


class _SequenceResampler:
    def __init__(self, levels: list[float]) -> None:
        self._levels = iter(levels)

    def resample_chunk(self, samples: np.ndarray, last: bool = False) -> np.ndarray:
        try:
            level = next(self._levels)
        except StopIteration:
            return np.empty(0, dtype=np.float32)
        return np.full(2560, level, dtype=np.float32)


class _Translator:
    def __init__(self) -> None:
        self.calls: list[tuple[str, TranslationDirection]] = []

    def translate(self, text: str, direction: TranslationDirection) -> str:
        self.calls.append((text, direction))
        return f"translated {text}"


def make_session(direction: TranslationDirection = TranslationDirection.ENGLISH_TO_SPANISH) -> LiveMicrophoneSession:
    return LiveMicrophoneSession(
        device=InputDevice(index=1, name="Test mic", channels=1, sample_rate=16000),
        direction=direction,
        models_dir=Path("."),
        local_user_name="Jaime",
    )


def audio_block(
    timestamp: float,
    *,
    discontinuity: bool = False,
    amplitude: int = 2200,
) -> AudioBlock:
    pcm = np.full(2560, amplitude, dtype=np.int16).tobytes()
    return AudioBlock(
        timestamp=timestamp,
        sample_rate=16000,
        channels=1,
        pcm_s16le=pcm,
        discontinuity=discontinuity,
    )


class LiveSessionAudioRoutingTests(unittest.TestCase):
    def test_audio_level_reports_rms_and_actual_disposition_before_emission(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        translator = _Translator()
        resampler = _SequenceResampler([0.0, 0.004, 0.008])
        worker = Thread(
            target=session._consume_source,
            args=(AudioSource.TEAMS, recognizer, translator, None),
            daemon=True,
        )
        events: list[SessionEvent] = []
        with patch(
            "babel.application.live_microphone.soxr.ResampleStream",
            return_value=resampler,
        ):
            worker.start()
            for index in range(3):
                session._on_teams_audio_block(audio_block(1.0 + index * 0.16, amplitude=0))

            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                try:
                    event = session.events.get(timeout=0.05)
                except Exception:
                    continue
                events.append(event)
                if sum(item.kind == "audio_level" for item in events) == 3:
                    break
            session._stop.set()
            worker.join(timeout=1)

        levels = [event for event in events if event.kind == "audio_level"]
        self.assertEqual(len(levels), 3)
        self.assertTrue(all(event.source is AudioSource.TEAMS for event in levels))
        self.assertEqual([event.asr_submitted for event in levels], [False, False, True])
        self.assertAlmostEqual(levels[0].signal_rms, 0.0)
        self.assertAlmostEqual(levels[1].signal_rms, 0.004)
        self.assertAlmostEqual(levels[2].signal_rms, 0.008)
        self.assertEqual(recognizer.streams[0].calls, 1)
        self.assertFalse(worker.is_alive())

    def test_below_gate_audio_is_sent_during_an_active_emission_for_endpointing(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        translator = _Translator()
        resampler = _SequenceResampler([0.008, 0.0, 0.004])
        worker = Thread(
            target=session._consume_source,
            args=(AudioSource.TEAMS, recognizer, translator, None),
            daemon=True,
        )
        events: list[SessionEvent] = []
        with patch(
            "babel.application.live_microphone.soxr.ResampleStream",
            return_value=resampler,
        ):
            worker.start()
            for index in range(3):
                session._on_teams_audio_block(audio_block(2.0 + index * 0.16, amplitude=0))

            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                try:
                    event = session.events.get(timeout=0.05)
                except Exception:
                    continue
                events.append(event)
                if sum(item.kind == "audio_level" for item in events) == 3:
                    break
            session._stop.set()
            worker.join(timeout=1)

        levels = [event for event in events if event.kind == "audio_level"]
        self.assertEqual(len(levels), 3)
        self.assertEqual([event.asr_submitted for event in levels], [True, True, True])
        self.assertAlmostEqual(levels[1].signal_rms, 0.0)
        self.assertAlmostEqual(levels[2].signal_rms, 0.004)
        self.assertEqual(recognizer.streams[0].calls, 3)
        self.assertFalse(worker.is_alive())

    def test_teams_capture_failure_publishes_safe_stage_and_code(self) -> None:
        session = make_session()

        session._on_teams_capture_error("read_audio", 0x88890010)

        event = session.events.get_nowait()
        self.assertEqual(event.kind, "teams_capture_error")
        self.assertIs(event.source, AudioSource.TEAMS)
        self.assertEqual(event.failure_stage, "read_audio")
        self.assertEqual(event.failure_code, 0x88890010)
        self.assertTrue(session._stop.is_set())

    def test_asr_failure_reports_source_and_safe_stage_without_exception_details(self) -> None:
        session = make_session()
        recognizer = _FailingRecognizer()
        worker = Thread(
            target=session._consume_source,
            args=(AudioSource.TEAMS, recognizer, _Translator(), None),
            daemon=True,
        )
        worker.start()
        session._on_teams_audio_block(audio_block(1.0))

        event = None
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                candidate = session.events.get(timeout=0.05)
            except Exception:
                continue
            if candidate.kind == "asr_error":
                event = candidate
                break

        worker.join(timeout=1)
        self.assertIsNotNone(event)
        assert event is not None
        self.assertIs(event.source, AudioSource.TEAMS)
        self.assertEqual(event.failure_stage, "recognize")
        self.assertNotIn("private native diagnostic", repr(event))
        self.assertFalse(worker.is_alive())

    def test_stereo_downmix_preserves_audio_when_channels_cancel_each_other(self) -> None:
        session = make_session()
        left = np.full(2560, 12000, dtype=np.int16)
        right = -left
        block = AudioBlock(
            timestamp=1.0,
            sample_rate=16000,
            channels=2,
            pcm_s16le=np.column_stack((left, right)).reshape(-1).tobytes(),
        )

        mono = session._to_mono_float(block)

        self.assertGreater(float(np.sqrt(np.mean(mono * mono))), 0.3)

    def test_stereo_downmix_averages_channels_when_they_do_not_cancel(self) -> None:
        session = make_session()
        left = np.full(2560, 4000, dtype=np.int16)
        right = np.full(2560, 8000, dtype=np.int16)
        block = AudioBlock(
            timestamp=1.0,
            sample_rate=16000,
            channels=2,
            pcm_s16le=np.column_stack((left, right)).reshape(-1).tobytes(),
        )

        mono = session._to_mono_float(block)

        self.assertAlmostEqual(float(np.mean(mono)), 6000 / 32768, places=6)

    def test_teams_blocks_stay_in_the_remote_queue(self) -> None:
        session = make_session()
        block = audio_block(1.0)

        session._on_teams_audio_block(block)

        self.assertIs(session._teams_audio_blocks.get_nowait(), block)
        self.assertTrue(session._microphone_audio_blocks.empty())
        self.assertTrue(session.events.empty())

    def test_teams_signal_below_gate_is_reported_and_skipped_until_gate_crosses(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        translator = _Translator()
        worker = Thread(
            target=session._consume_source,
            args=(AudioSource.TEAMS, recognizer, translator, None),
            daemon=True,
        )
        worker.start()
        try:
            session._on_teams_audio_block(audio_block(1.0, amplitude=100))
            session._on_teams_audio_block(audio_block(1.16, amplitude=100))

            events = [session.events.get(timeout=1)]
            self.assertEqual(events[0].kind, "teams_signal_below_asr_gate")
            self.assertIs(events[0].source, AudioSource.TEAMS)
            self.assertFalse(recognizer.streams[0].pushed.wait(timeout=0.05))

            for index in range(3):
                session._on_teams_audio_block(audio_block(2.0 + index * 0.16))

            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                try:
                    event = session.events.get(timeout=0.05)
                except Exception:
                    continue
                events.append(event)
                if event.kind == "message":
                    break

            self.assertTrue(recognizer.streams[0].pushed.is_set())
            self.assertEqual(
                [event.kind for event in events].count("teams_signal_below_asr_gate"), 1
            )
            at_gate = [
                event for event in events if event.kind == "teams_signal_at_asr_gate"
            ]
            self.assertEqual(len(at_gate), 1)
            self.assertIs(at_gate[0].source, AudioSource.TEAMS)
            self.assertIn("message", [event.kind for event in events])
        finally:
            session._stop.set()
            worker.join(timeout=1)

    def test_partial_hypotheses_update_and_only_final_text_becomes_a_message(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        translator = _Translator()
        worker = Thread(
            target=session._consume_source,
            args=(AudioSource.TEAMS, recognizer, translator, None),
            daemon=True,
        )
        worker.start()
        for index in range(3):
            session._on_teams_audio_block(audio_block(10.0 + index * 0.16))

        events: list[SessionEvent] = []
        deadline = datetime.now().timestamp() + 2
        while datetime.now().timestamp() < deadline:
            try:
                event = session.events.get(timeout=0.05)
            except Exception:
                continue
            events.append(event)
            if event.kind == "message":
                break
        session._stop.set()
        worker.join(timeout=1)

        hypotheses = [event.hypothesis_text for event in events if event.kind == "hypothesis"]
        messages = [event.message for event in events if event.kind == "message"]
        self.assertEqual(hypotheses, ["hello", "hello there"])
        # Provisional text may also be translated for the card, but only the final text is a message.
        self.assertIn(("hello there", TranslationDirection.ENGLISH_TO_SPANISH), translator.calls)
        self.assertEqual(len(messages), 1)
        message = messages[0]
        assert message is not None
        self.assertEqual(message.original_text, "hello there")
        self.assertEqual(message.translated_text, "translated hello there")
        self.assertEqual(message.author_label, "Voz sin clasificar")
        self.assertIsNone(message.participant_name)
        self.assertEqual(recognizer.languages, ["en-US"])
        self.assertTrue(recognizer.streams[0].closed)

    def test_silence_before_speech_is_not_sent_to_asr(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        translator = _Translator()
        worker = Thread(
            target=session._consume_source,
            args=(AudioSource.TEAMS, recognizer, translator, None),
            daemon=True,
        )
        worker.start()
        try:
            silence = AudioBlock(
                timestamp=9.0,
                sample_rate=16000,
                channels=1,
                pcm_s16le=np.zeros(2560, dtype=np.int16).tobytes(),
                is_silence=True,
            )
            session._on_teams_audio_block(silence)
            deadline = time.monotonic() + 1
            while not session._teams_audio_blocks.empty() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(session._teams_audio_blocks.empty())
            time.sleep(0.05)
            self.assertFalse(recognizer.streams[0].pushed.is_set())

            for index in range(3):
                session._on_teams_audio_block(audio_block(10.0 + index * 0.16))
            message = None
            deadline = datetime.now().timestamp() + 2
            while datetime.now().timestamp() < deadline:
                try:
                    event = session.events.get(timeout=0.05)
                except Exception:
                    continue
                if event.kind == "message":
                    message = event.message
                    break
            self.assertIsNotNone(message)
        finally:
            session._stop.set()
            worker.join(timeout=1)

    def test_spanish_direction_sets_asr_locale_and_mic_name(self) -> None:
        session = make_session(TranslationDirection.SPANISH_TO_ENGLISH)
        recognizer = _Recognizer()
        translator = _Translator()
        worker = Thread(
            target=session._consume_source,
            args=(AudioSource.LOCAL_MICROPHONE, recognizer, translator, None),
            daemon=True,
        )
        worker.start()
        for index in range(3):
            session._on_microphone_audio_block(audio_block(20.0 + index * 0.16))

        message = None
        deadline = datetime.now().timestamp() + 2
        while datetime.now().timestamp() < deadline:
            try:
                event = session.events.get(timeout=0.05)
            except Exception:
                continue
            if event.kind == "message":
                message = event.message
                break
        session._stop.set()
        worker.join(timeout=1)

        self.assertEqual(recognizer.languages, ["es-ES"])
        self.assertIsNotNone(message)
        assert message is not None
        self.assertEqual(message.author_label, "Jaime")
        self.assertEqual(translator.calls[0][1], TranslationDirection.SPANISH_TO_ENGLISH)

    def test_queue_overrun_drops_oldest_audio_without_marking_a_discontinuity(self) -> None:
        session = make_session()
        session._teams_audio_blocks = AudioBlockQueue(capacity_seconds=0.32)
        session._on_teams_audio_block(audio_block(1.0))
        session._on_teams_audio_block(audio_block(2.0))
        session._on_teams_audio_block(audio_block(3.0))

        queued = session._teams_audio_blocks.get_nowait()
        self.assertEqual(queued.timestamp, 2.0)
        self.assertFalse(queued.discontinuity)
        event = session.events.get_nowait()
        self.assertEqual(event.kind, "audio_queue_overrun")
        self.assertTrue(session.events.empty())


if __name__ == "__main__":
    unittest.main()
