from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Event, Thread
import unittest
import time

import numpy as np

from babel.adapters.audio.windows.wasapi_microphone import AudioBlock, InputDevice
from babel.application.live_microphone import LiveMicrophoneSession, SessionEvent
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


def audio_block(timestamp: float, *, discontinuity: bool = False) -> AudioBlock:
    pcm = np.full(2560, 2200, dtype=np.int16).tobytes()
    return AudioBlock(
        timestamp=timestamp,
        sample_rate=16000,
        channels=1,
        pcm_s16le=pcm,
        discontinuity=discontinuity,
    )


class LiveSessionAudioRoutingTests(unittest.TestCase):
    def test_teams_blocks_stay_in_the_remote_queue(self) -> None:
        session = make_session()
        block = audio_block(1.0)

        session._on_teams_audio_block(block)

        self.assertIs(session._teams_audio_blocks.get_nowait(), block)
        self.assertTrue(session._microphone_audio_blocks.empty())
        self.assertEqual(session.events.get_nowait().kind, "teams_audio_detected")

    def test_partial_hypotheses_update_and_only_final_text_is_translated(self) -> None:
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
        self.assertEqual(translator.calls, [("hello there", TranslationDirection.ENGLISH_TO_SPANISH)])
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

    def test_queue_overrun_marks_recent_block_as_discontinuous(self) -> None:
        session = make_session()
        session._teams_audio_blocks = __import__("queue").Queue(maxsize=2)
        session._on_teams_audio_block(audio_block(1.0))
        session._on_teams_audio_block(audio_block(2.0))
        session._on_teams_audio_block(audio_block(3.0))

        queued = session._teams_audio_blocks.get_nowait()
        self.assertEqual(queued.timestamp, 3.0)
        self.assertTrue(queued.discontinuity)
        self.assertEqual(session.events.get_nowait().kind, "teams_audio_detected")
        self.assertEqual(session.events.get_nowait().kind, "audio_queue_overrun")


if __name__ == "__main__":
    unittest.main()
