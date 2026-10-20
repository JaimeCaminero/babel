from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import queue
import threading
import time
import unittest
from threading import Event, Thread
from unittest.mock import patch

import numpy as np

from babel.adapters.audio.windows.wasapi_microphone import AudioBlock, InputDevice
from babel.adapters.windows_performance import logical_processors_in_top_class
from babel.application.live_microphone import (
    ASR_CHUNK_SAMPLES,
    PRE_ROLL_CHUNKS,
    AudioBlockQueue,
    LiveMicrophoneSession,
    SessionEvent,
    _SourceState,
    _TranslationWork,
)
from babel.application.asr_experiments import AsrExperimentOptions, UtteranceAudioBuffer
from babel.application.local_models import ModelPreloader, ModelsMissingError
from babel.domain.types import AudioSource, TranslationDirection


@dataclass
class _Result:
    text: str
    is_final: bool


class _CyclingStream:
    """Every third push confirms the utterance, so utterances can repeat."""

    def __init__(self, owner: "_Recognizer") -> None:
        self.owner = owner
        self.calls = 0
        self.sizes: list[int] = []
        self.closed = False

    def push(self, samples: np.ndarray, sample_rate: int = 16000) -> list[_Result]:
        assert samples.dtype == np.float32
        self.calls += 1
        self.sizes.append(samples.size)
        self.owner.push_threads.add(threading.current_thread().name)
        step = (self.calls - 1) % 3
        utterance = (self.calls - 1) // 3 + 1
        if step == 0:
            return [_Result(f"part {utterance}", False)]
        if step == 1:
            return [_Result(f"part {utterance} more", False)]
        return [_Result(f"utterance {utterance}", True)]

    def close(self) -> None:
        self.closed = True


class _Recognizer:
    def __init__(self) -> None:
        self.languages: list[str] = []
        self.streams: list[_CyclingStream] = []
        self.push_threads: set[str] = set()
        self.closed = False

    def open_stream(self, language_code: str) -> _CyclingStream:
        self.languages.append(language_code)
        stream = _CyclingStream(self)
        self.streams.append(stream)
        return stream

    def close(self) -> None:
        self.closed = True


class _FinalStream:
    def __init__(self, text: str = "streaming final") -> None:
        self.text = text

    def push(self, samples: np.ndarray, sample_rate: int = 16000) -> list[_Result]:
        return [_Result("provisional words", False), _Result(self.text, True)]

    def close(self) -> None:
        pass


class _OfflineSecondPassRecognizer(_Recognizer):
    def __init__(self, result: str = "offline final", failure: Exception | None = None) -> None:
        super().__init__()
        self.offline_result = result
        self.offline_failure = failure
        self.offline_calls: list[tuple[np.ndarray, str, int]] = []

    def recognize_f32(
        self, samples: np.ndarray, language_code: str, sample_rate: int = 16000
    ) -> str:
        self.offline_calls.append((samples.copy(), language_code, sample_rate))
        if self.offline_failure is not None:
            raise self.offline_failure
        return self.offline_result


class _Translator:
    def __init__(self, gate: Event | None = None) -> None:
        self.calls: list[tuple[str, TranslationDirection]] = []
        self.threads: set[str] = set()
        self.gate = gate

    def translate(self, text: str, direction: TranslationDirection) -> str:
        self.threads.add(threading.current_thread().name)
        if self.gate is not None:
            self.gate.wait(timeout=5)
        self.calls.append((text, direction))
        return f"translated {text}"


def make_session(**kwargs) -> LiveMicrophoneSession:
    return LiveMicrophoneSession(
        device=InputDevice(index=1, name="Test mic", channels=1, sample_rate=16000),
        direction=TranslationDirection.ENGLISH_TO_SPANISH,
        models_dir=Path("."),
        local_user_name="Jaime",
        **kwargs,
    )


def block(timestamp: float, *, samples: int = ASR_CHUNK_SAMPLES, amplitude: int = 2200, rate: int = 16000,
          discontinuity: bool = False) -> AudioBlock:
    return AudioBlock(
        timestamp=timestamp,
        sample_rate=rate,
        channels=1,
        pcm_s16le=np.full(samples, amplitude, dtype=np.int16).tobytes(),
        discontinuity=discontinuity,
    )


def collect(session: LiveMicrophoneSession, until, timeout: float = 3.0) -> list[SessionEvent]:
    events: list[SessionEvent] = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            events.append(session.events.get(timeout=0.05))
        except queue.Empty:
            continue
        if until(events):
            break
    return events


class AudioBlockQueueTests(unittest.TestCase):
    def test_capacity_is_measured_in_seconds_of_audio(self) -> None:
        pending = AudioBlockQueue(capacity_seconds=1.0)
        for index in range(10):
            self.assertEqual(pending.put(block(index * 0.1, samples=1600)), 0)  # 100 ms each

        self.assertAlmostEqual(pending.pending_seconds, 1.0)

    def test_overflow_drops_oldest_blocks_and_keeps_recent_audio_unmarked(self) -> None:
        pending = AudioBlockQueue(capacity_seconds=0.3)
        for index in range(5):
            pending.put(block(float(index), samples=1600))

        kept = [pending.get_nowait() for _ in range(3)]
        self.assertEqual([item.timestamp for item in kept], [2.0, 3.0, 4.0])
        self.assertFalse(any(item.discontinuity for item in kept))
        self.assertTrue(pending.empty())

    def test_dropping_a_capture_discontinuity_moves_it_to_the_next_block(self) -> None:
        pending = AudioBlockQueue(capacity_seconds=0.2)
        pending.put(block(0.0, samples=1600, discontinuity=True))
        pending.put(block(1.0, samples=1600))
        pending.put(block(2.0, samples=1600))

        first = pending.get_nowait()
        self.assertEqual(first.timestamp, 1.0)
        self.assertTrue(first.discontinuity)

    def test_get_waits_for_audio_and_times_out_when_empty(self) -> None:
        pending = AudioBlockQueue(capacity_seconds=1.0)
        with self.assertRaises(queue.Empty):
            pending.get(timeout=0.01)
        Thread(target=lambda: (time.sleep(0.05), pending.put(block(1.0)))).start()
        self.assertEqual(pending.get(timeout=1).timestamp, 1.0)


class OptionalSecondPassTests(unittest.TestCase):
    def _process_final(
        self,
        *,
        enabled: bool,
        offline_result: str = "offline final",
        offline_failure: Exception | None = None,
        max_samples: int = 480_000,
    ):
        session = make_session(asr_experiments=AsrExperimentOptions(second_pass=enabled))
        recognizer = _OfflineSecondPassRecognizer(offline_result, offline_failure)
        state = _SourceState(
            AudioSource.TEAMS,
            session._teams_audio_blocks,
            stream=_FinalStream(),
            second_pass_audio=UtteranceAudioBuffer(max_samples) if enabled else None,
        )
        work = _TranslationWork(4)
        session._process_block(state, block(1.0), recognizer, work)
        return session, recognizer, work

    def test_second_pass_is_opt_in_and_only_replaces_final_text(self) -> None:
        session, recognizer, work = self._process_final(enabled=True)
        self.assertEqual(recognizer.offline_calls, [])
        work.close()
        translator = _Translator()
        session._post_process(work, translator, None, recognizer)

        self.assertEqual(len(recognizer.offline_calls), 1)
        samples, language_code, sample_rate = recognizer.offline_calls[0]
        self.assertEqual(samples.size, ASR_CHUNK_SAMPLES)
        self.assertEqual(language_code, "en-US")
        self.assertEqual(sample_rate, 16000)
        metrics = session.asr_experiment_metrics["second_pass"]
        self.assertEqual(metrics["used"], 1)
        teams_metrics = metrics["by_source_and_language"]["teams/en-es"]
        self.assertEqual(teams_metrics["used"], 1)
        self.assertGreaterEqual(teams_metrics["capture_to_translation_count"], 1)
        events = []
        while not session.events.empty():
            events.append(session.events.get_nowait())
        self.assertTrue(any(item.kind == "hypothesis" for item in events))
        self.assertFalse(any(item.hypothesis_text == "offline final" for item in events))
        self.assertTrue(any(item.kind == "message" and item.message.original_text == "offline final" for item in events))
        self.assertEqual(translator.calls[0][0], "offline final")

    def test_second_pass_error_keeps_streaming_final(self) -> None:
        session, recognizer, work = self._process_final(
            enabled=True, offline_failure=RuntimeError("synthetic failure")
        )
        work.close()
        session._post_process(work, _Translator(), None, recognizer)

        self.assertEqual(len(recognizer.offline_calls), 1)
        self.assertEqual(session.asr_experiment_metrics["second_pass"]["fallbacks"], 1)
        self.assertTrue(
            any(
                item.kind == "message" and item.message.original_text == "streaming final"
                for item in list(session.events.queue)
            )
        )

    def test_second_pass_empty_result_keeps_streaming_final(self) -> None:
        session, recognizer, work = self._process_final(enabled=True, offline_result=" ")
        work.close()
        session._post_process(work, _Translator(), None, recognizer)

        self.assertEqual(session.asr_experiment_metrics["second_pass"]["empty_results"], 1)
        self.assertTrue(
            any(
                item.kind == "message" and item.message.original_text == "streaming final"
                for item in list(session.events.queue)
            )
        )

    def test_second_pass_buffer_overflow_keeps_streaming_final_without_call(self) -> None:
        session, recognizer, work = self._process_final(enabled=True, max_samples=100)
        work.close()
        session._post_process(work, _Translator(), None, recognizer)

        self.assertEqual(recognizer.offline_calls, [])
        self.assertEqual(session.asr_experiment_metrics["second_pass"]["buffer_overflows"], 1)

    def test_default_session_does_not_run_offline_recognition(self) -> None:
        session, recognizer, work = self._process_final(enabled=False)
        work.close()
        session._post_process(work, _Translator(), None, recognizer)

        self.assertEqual(recognizer.offline_calls, [])
        self.assertIsNone(session.asr_experiment_metrics["second_pass"])

    def test_signal_diagnostics_opt_in_records_only_aggregate_pipeline_latency(self) -> None:
        session = make_session(asr_experiments=AsrExperimentOptions(diagnose_signal=True))
        state = _SourceState(AudioSource.TEAMS, session._teams_audio_blocks, stream=_FinalStream())
        work = _TranslationWork(4)
        session._process_block(state, block(1.0), _OfflineSecondPassRecognizer("unused"), work)
        work.close()
        session._post_process(work, _Translator(), None)

        metrics = session.asr_experiment_metrics["pipeline_latency"]
        teams_metrics = metrics["by_source_and_language"]["teams/en-es"]
        self.assertEqual(metrics["capture_to_provisional_count"], 1)
        self.assertEqual(teams_metrics["capture_to_translation_count"], 1)
        self.assertNotIn("text", metrics)
        self.assertIsNone(session.asr_experiment_metrics["second_pass"])


class SessionQueueOverrunTests(unittest.TestCase):
    def test_overrun_keeps_recent_audio_without_resetting_recognition_and_is_reported_once(self) -> None:
        session = make_session()
        session._teams_audio_blocks = AudioBlockQueue(capacity_seconds=0.3)
        for index in range(6):
            session._on_teams_audio_block(block(float(index), samples=1600))

        queued = session._teams_audio_blocks.get_nowait()
        self.assertEqual(queued.timestamp, 3.0)
        self.assertFalse(queued.discontinuity)
        event = session.events.get_nowait()
        self.assertEqual(event.kind, "audio_queue_overrun")
        self.assertIs(event.source, AudioSource.TEAMS)
        self.assertTrue(session.events.empty())

    def test_default_queue_holds_at_least_five_seconds_per_source(self) -> None:
        session = make_session()
        self.assertGreaterEqual(session._teams_audio_blocks.capacity_seconds, 5.0)
        self.assertGreaterEqual(session._microphone_audio_blocks.capacity_seconds, 5.0)


class SingleAsrWorkerTests(unittest.TestCase):
    def _run_pipeline(self, session, recognizer, translator) -> Thread:
        worker = Thread(
            target=session._run_pipeline,
            args=(recognizer, translator, None),
            name="babel-asr-test",
            daemon=True,
        )
        worker.start()
        return worker

    def test_one_asr_thread_serves_both_sources_with_separate_streams(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        translator = _Translator()
        worker = self._run_pipeline(session, recognizer, translator)
        for index in range(3):
            session._on_teams_audio_block(block(1.0 + index * 0.16))
            session._on_microphone_audio_block(block(1.0 + index * 0.16))

        events = collect(session, lambda items: sum(e.kind == "message" for e in items) == 2)
        session._stop.set()
        worker.join(timeout=2)

        messages = [e.message for e in events if e.kind == "message"]
        self.assertEqual({m.source for m in messages}, {AudioSource.TEAMS, AudioSource.LOCAL_MICROPHONE})
        self.assertEqual(recognizer.languages, ["en-US", "en-US"])
        self.assertEqual(recognizer.push_threads, {"babel-asr-test"})
        self.assertEqual([stream.calls for stream in recognizer.streams], [3, 3])
        self.assertTrue(all(stream.closed for stream in recognizer.streams))
        self.assertFalse(worker.is_alive())

    def test_translation_runs_outside_the_asr_thread_and_does_not_block_recognition(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        gate = Event()
        translator = _Translator(gate)
        worker = self._run_pipeline(session, recognizer, translator)
        try:
            for index in range(4):
                session._on_teams_audio_block(block(1.0 + index * 0.16))

            # Translation of utterance 1 is blocked; recognition must still reach utterance 2.
            events = collect(
                session,
                lambda items: any(e.kind == "hypothesis" and e.hypothesis_text == "part 2" for e in items),
            )
            self.assertIn("part 2", [e.hypothesis_text for e in events if e.kind == "hypothesis"])
            self.assertNotIn("message", [e.kind for e in events])
            self.assertNotIn("babel-asr-test", translator.threads)

            gate.set()
            events += collect(session, lambda items: any(e.kind == "message" for e in items))
            self.assertEqual([m.message.original_text for m in events if m.kind == "message"], ["utterance 1"])
        finally:
            gate.set()
            session._stop.set()
            worker.join(timeout=2)

    def test_full_translation_queue_holds_recognition_back_and_still_stops_cleanly(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        gate = Event()
        with patch("babel.application.live_microphone.FINALS_QUEUE_CAPACITY", 1):
            worker = self._run_pipeline(session, recognizer, _Translator(gate))
            try:
                # Utterance 1 is being translated, 2 waits in the queue, 3 cannot be queued.
                for index in range(9):
                    session._on_teams_audio_block(block(1.0 + index * 0.16))
                deadline = time.monotonic() + 2
                while (
                    not recognizer.streams or recognizer.streams[0].calls < 9
                ) and time.monotonic() < deadline:
                    time.sleep(0.01)
                time.sleep(0.2)
                self.assertTrue(worker.is_alive())
            finally:
                # Stopping must release recognition from the full queue; the
                # translation already in progress is allowed to finish.
                session._stop.set()
                gate.set()
                worker.join(timeout=2)
        self.assertFalse(worker.is_alive())

    def test_hypotheses_and_their_message_share_an_utterance_id(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        worker = self._run_pipeline(session, recognizer, _Translator())
        for index in range(4):
            session._on_teams_audio_block(block(1.0 + index * 0.16))

        events = collect(
            session,
            lambda items: any(e.kind == "message" for e in items)
            and any(e.kind == "hypothesis" and e.hypothesis_text == "part 2" for e in items),
        )
        session._stop.set()
        worker.join(timeout=2)

        first = {e.utterance_id for e in events if e.kind == "hypothesis" and e.hypothesis_text.startswith("part 1")}
        message_ids = {e.utterance_id for e in events if e.kind == "message"}
        second = {e.utterance_id for e in events if e.kind == "hypothesis" and e.hypothesis_text == "part 2"}
        self.assertEqual(len(first), 1)
        self.assertEqual(message_ids, first)
        self.assertEqual(len(second), 1)
        self.assertNotEqual(second, first)

    def test_provisional_text_is_translated_for_its_own_emission(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        worker = self._run_pipeline(session, recognizer, _Translator())
        try:
            session._on_teams_audio_block(block(1.0))
            events = collect(session, lambda items: any(e.kind == "hypothesis_translation" for e in items))
        finally:
            session._stop.set()
            worker.join(timeout=2)

        hypothesis = next(e for e in events if e.kind == "hypothesis")
        provisional = next(e for e in events if e.kind == "hypothesis_translation")
        self.assertEqual(provisional.translated_text, "translated part 1")
        self.assertEqual(provisional.utterance_id, hypothesis.utterance_id)
        self.assertIs(provisional.source, AudioSource.TEAMS)
        self.assertNotIn("message", [e.kind for e in events])

    def test_failed_provisional_translation_keeps_the_session_running(self) -> None:
        class _FailsOnProvisional(_Translator):
            def translate(self, text: str, direction: TranslationDirection) -> str:
                if text.startswith("part"):
                    raise RuntimeError("provisional failure")
                return super().translate(text, direction)

        session = make_session()
        worker = self._run_pipeline(session, _Recognizer(), _FailsOnProvisional())
        try:
            for index in range(3):
                session._on_teams_audio_block(block(1.0 + index * 0.16))
            events = collect(session, lambda items: any(e.kind == "message" for e in items))
        finally:
            session._stop.set()
            worker.join(timeout=2)

        kinds = [e.kind for e in events]
        self.assertIn("message", kinds)
        self.assertNotIn("translation_error", kinds)
        self.assertNotIn("hypothesis_translation", kinds)

    def test_backlog_is_reported_while_a_source_falls_behind_and_cleared_when_it_catches_up(self) -> None:
        session = make_session()
        started = Event()
        release = Event()

        class _SlowStream(_CyclingStream):
            def push(self, samples, sample_rate=16000):
                started.set()
                release.wait(timeout=5)
                return []

        class _SlowRecognizer(_Recognizer):
            def open_stream(self, language_code):
                stream = _SlowStream(self)
                self.streams.append(stream)
                return stream

        worker = self._run_pipeline(session, _SlowRecognizer(), _Translator())
        try:
            session._on_teams_audio_block(block(0.0))
            self.assertTrue(started.wait(timeout=2))
            for index in range(12):  # 1.92 s of audio piles up while ASR is stuck
                session._on_teams_audio_block(block(1.0 + index * 0.16))
            release.set()
            events = collect(
                session,
                lambda items: any(e.kind == "audio_backlog_cleared" for e in items),
            )
        finally:
            release.set()
            session._stop.set()
            worker.join(timeout=2)

        backlog = [e for e in events if e.kind == "audio_backlog"]
        self.assertEqual(len(backlog), 1)
        self.assertIs(backlog[0].source, AudioSource.TEAMS)
        self.assertIn("audio_backlog_cleared", [e.kind for e in events])

    def test_confirmed_text_is_translated_before_pending_provisional_text(self) -> None:
        from babel.application.live_microphone import _FinalSegment, _TranslationWork

        work = _TranslationWork(capacity=4)
        work.put_hypothesis(AudioSource.LOCAL_MICROPHONE, 7, "next words")
        work.put_final(_FinalSegment(AudioSource.TEAMS, "done", 3, 1.0), Event())

        first = work.take(timeout=0)
        second = work.take(timeout=0)
        self.assertIsInstance(first, _FinalSegment)
        self.assertEqual(second, (AudioSource.LOCAL_MICROPHONE, 7, "next words"))

    def test_only_the_latest_provisional_text_per_source_waits_and_confirmation_drops_it(self) -> None:
        from babel.application.live_microphone import _FinalSegment, _TranslationWork

        work = _TranslationWork(capacity=4)
        work.put_hypothesis(AudioSource.TEAMS, 1, "hel")
        work.put_hypothesis(AudioSource.TEAMS, 1, "hello")
        self.assertEqual(work.take(timeout=0), (AudioSource.TEAMS, 1, "hello"))
        self.assertIsNone(work.take(timeout=0))

        work.put_hypothesis(AudioSource.TEAMS, 2, "stale")
        work.put_final(_FinalSegment(AudioSource.TEAMS, "final", 2, 1.0), Event())
        self.assertIsInstance(work.take(timeout=0), _FinalSegment)
        self.assertIsNone(work.take(timeout=0))
        self.assertTrue(work.is_confirmed(AudioSource.TEAMS, 2))

    def test_gate_opening_sends_preceding_skipped_audio_as_pre_roll(self) -> None:
        session = make_session()
        recognizer = _Recognizer()
        worker = self._run_pipeline(session, recognizer, _Translator())
        try:
            for index in range(PRE_ROLL_CHUNKS + 2):
                session._on_teams_audio_block(block(1.0 + index * 0.16, amplitude=60))
            session._on_teams_audio_block(block(2.0))

            collect(session, lambda items: any(e.kind == "hypothesis" for e in items))
            stream = recognizer.streams[0]
            self.assertEqual(stream.sizes[0], ASR_CHUNK_SAMPLES * (PRE_ROLL_CHUNKS + 1))
        finally:
            session._stop.set()
            worker.join(timeout=2)


class RemoteParticipantNameTests(unittest.TestCase):
    def _messages(self, session, labeler):
        worker = Thread(target=session._run_pipeline, args=(_Recognizer(), _Translator(), labeler), daemon=True)
        worker.start()
        try:
            for index in range(3):
                session._on_teams_audio_block(block(1.0 + index * 0.16))
            return collect(session, lambda items: any(e.kind == "message" for e in items))
        finally:
            session._stop.set()
            worker.join(timeout=2)

    def test_remote_messages_carry_the_call_participant_name_instead_of_acoustic_labels(self) -> None:
        class _Labeler:
            calls = 0

            def label(self, audio):
                _Labeler.calls += 1
                return "Participante 1"

        session = make_session(remote_participant_name=lambda: "Lucía Martín Ruiz")
        events = self._messages(session, _Labeler())

        message = next(e.message for e in events if e.kind == "message")
        self.assertEqual(message.participant_name, "Lucía Martín Ruiz")
        self.assertEqual(message.author_label, "Lucía Martín Ruiz")
        self.assertEqual(_Labeler.calls, 0)
        announced = [e for e in events if e.kind == "remote_participant"]
        self.assertEqual([e.participant_name for e in announced], ["Lucía Martín Ruiz"])

    def test_participant_is_announced_as_soon_as_the_pipeline_starts(self) -> None:
        session = make_session(remote_participant_name=lambda: "Lucía Martín Ruiz")
        worker = Thread(target=session._run_pipeline, args=(_Recognizer(), _Translator(), None), daemon=True)
        worker.start()
        try:
            events = collect(session, lambda items: any(e.kind == "remote_participant" for e in items), 1)
        finally:
            session._stop.set()
            worker.join(timeout=2)
        self.assertEqual(
            [e.participant_name for e in events if e.kind == "remote_participant"], ["Lucía Martín Ruiz"]
        )

    def test_without_a_call_window_the_acoustic_fallback_is_kept(self) -> None:
        session = make_session(remote_participant_name=lambda: None)
        events = self._messages(session, None)

        message = next(e.message for e in events if e.kind == "message")
        self.assertIsNone(message.participant_name)
        self.assertEqual(message.author_label, "Voz sin clasificar")
        self.assertNotIn("remote_participant", [e.kind for e in events])


class _EmptyFinalStream(_CyclingStream):
    def push(self, samples: np.ndarray, sample_rate: int = 16000) -> list[_Result]:
        self.calls += 1
        self.sizes.append(samples.size)
        return [_Result("", True)] if self.calls == 1 else []


class _EmptyFinalRecognizer(_Recognizer):
    def open_stream(self, language_code: str) -> _CyclingStream:
        stream = _EmptyFinalStream(self)
        self.streams.append(stream)
        return stream


class EmptyFinalTests(unittest.TestCase):
    def test_final_without_text_closes_the_emission_so_quiet_audio_is_skipped_again(self) -> None:
        session = make_session()
        recognizer = _EmptyFinalRecognizer()
        worker = Thread(target=session._run_pipeline, args=(recognizer, _Translator(), None), daemon=True)
        worker.start()
        try:
            session._on_teams_audio_block(block(1.0))
            for index in range(3):
                session._on_teams_audio_block(block(2.0 + index * 0.16, amplitude=60))
            collect(
                session,
                lambda items: sum(e.kind == "audio_level" for e in items) == 4,
            )
            self.assertEqual(recognizer.streams[0].calls, 1)
        finally:
            session._stop.set()
            worker.join(timeout=2)


class _WarmupStream:
    def __init__(self) -> None:
        self.pushed = 0
        self.closed = False

    def push(self, samples: np.ndarray, sample_rate: int = 16000) -> list[_Result]:
        self.pushed += samples.size
        return []

    def close(self) -> None:
        self.closed = True


class _WarmupRecognizer(_Recognizer):
    def open_stream(self, language_code: str):
        self.languages.append(language_code)
        stream = _WarmupStream()
        self.streams.append(stream)  # type: ignore[arg-type]
        return stream


def _models_dir_with_files(root: Path) -> Path:
    models = root / ".models"
    (root / ".toolcache" / "NeMoSpeech" / "bin").mkdir(parents=True)
    (root / ".toolcache" / "NeMoSpeech" / "bin" / "nemo_speech_asr_c.dll").write_bytes(b"")
    gguf = models / "asr" / "nemo-speech" / "nvidia" / "nemotron-3.5-asr-streaming-0.6b" / "rev"
    gguf.mkdir(parents=True)
    (gguf / "model.q8_0.gguf").write_bytes(b"")
    for direction in TranslationDirection:
        ct2 = models / "mt" / direction.model_slug / "ct2"
        ct2.mkdir(parents=True)
        (ct2 / "model.bin").write_bytes(b"")
        (models / "mt" / direction.model_slug / "source.spm").write_bytes(b"")
        (models / "mt" / direction.model_slug / "target.spm").write_bytes(b"")
    return models


class ModelPreloaderTests(unittest.TestCase):
    def test_preloader_warms_both_languages_and_both_translation_directions(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            recognizer = _WarmupRecognizer()
            translator = _Translator()
            preloader = ModelPreloader(
                _models_dir_with_files(Path(tmp)),
                recognizer_factory=lambda runtime, model: recognizer,
                translator_factory=lambda path: translator,
                speaker_extractor_factory=lambda path: None,
            )
            preloader.start()
            models = preloader.wait(Event())

            self.assertIsNotNone(models)
            self.assertEqual(preloader.status, "ready")
            self.assertEqual(sorted(recognizer.languages), ["en-US", "es-ES"])
            self.assertTrue(all(stream.pushed > 0 and stream.closed for stream in recognizer.streams))
            self.assertEqual(
                {direction for _, direction in translator.calls}, set(TranslationDirection)
            )
            preloader.close()
            self.assertTrue(recognizer.closed)

    def test_missing_models_are_reported_without_loading_the_recognizer(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            factory_calls: list[object] = []
            preloader = ModelPreloader(
                Path(tmp) / ".models",
                recognizer_factory=lambda runtime, model: factory_calls.append(model),
            )
            preloader.start()
            with self.assertRaises(ModelsMissingError):
                preloader.wait(Event())
            self.assertEqual(preloader.status, "missing")
            self.assertEqual(factory_calls, [])

    def test_session_uses_preloaded_models_and_leaves_them_open_when_it_stops(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            recognizer = _Recognizer()
            preloader = ModelPreloader(
                _models_dir_with_files(Path(tmp)),
                recognizer_factory=lambda runtime, model: recognizer,
                translator_factory=lambda path: _Translator(),
                speaker_extractor_factory=lambda path: None,
            )
            preloader.start()
            preloader.wait(Event())
            recognizer.languages.clear()
            session = make_session(model_preloader=preloader)

            with patch("babel.application.live_microphone.WasapiMicrophoneCapture") as mic, patch(
                "babel.application.live_microphone.TeamsProcessLoopbackCapture"
            ) as teams:
                mic.return_value.run = lambda on_started, on_error: None
                teams.return_value.run = lambda stop, on_started, on_block, on_error: None
                session.start()
                events = collect(session, lambda items: any(e.kind == "waiting_for_audio" for e in items))
                session.stop_and_discard()
                self.assertTrue(session.wait_until_stopped(timeout=3))

            self.assertNotIn("loading_models", [e.kind for e in events])
            self.assertFalse(recognizer.closed)
            preloader.close()

    def test_session_with_an_output_device_captures_that_whole_output(self) -> None:
        import tempfile

        from babel.adapters.audio.windows.output_loopback import OutputDevice

        with tempfile.TemporaryDirectory() as tmp:
            preloader = ModelPreloader(
                _models_dir_with_files(Path(tmp)),
                recognizer_factory=lambda runtime, model: _Recognizer(),
                translator_factory=lambda path: _Translator(),
                speaker_extractor_factory=lambda path: None,
            )
            preloader.start()
            preloader.wait(Event())
            output = OutputDevice(7, "Auriculares")
            session = make_session(model_preloader=preloader, output_device=output)
            with patch("babel.application.live_microphone.WasapiMicrophoneCapture") as mic, patch(
                "babel.application.live_microphone.OutputLoopbackCapture"
            ) as whole_output, patch(
                "babel.application.live_microphone.TeamsProcessLoopbackCapture"
            ) as process_loopback:
                mic.return_value.run = lambda on_started, on_error: None
                whole_output.return_value.run = lambda stop, on_started, on_block, on_error: None
                session.start()
                collect(session, lambda items: any(e.kind == "waiting_for_audio" for e in items))
                session.stop_and_discard()
                self.assertTrue(session.wait_until_stopped(timeout=3))

            whole_output.assert_called_once_with(output)
            process_loopback.assert_not_called()
            preloader.close()

    def test_session_reports_missing_models_from_the_preloader(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            preloader = ModelPreloader(Path(tmp) / ".models")
            preloader.start()
            session = make_session(model_preloader=preloader)
            session.start()
            events = collect(session, lambda items: any(e.kind == "stopped" for e in items))
            self.assertIn("models_missing", [e.kind for e in events])


class WindowsPerformanceTests(unittest.TestCase):
    def test_thread_count_uses_only_the_highest_efficiency_class(self) -> None:
        # (efficiency class, logical processors) per physical core
        cores = [(1, 2), (1, 2)] + [(0, 1)] * 10
        self.assertEqual(logical_processors_in_top_class(cores), 4)

    def test_uniform_cpu_uses_every_logical_processor(self) -> None:
        self.assertEqual(logical_processors_in_top_class([(0, 2)] * 6), 12)

    def test_empty_topology_gives_no_recommendation(self) -> None:
        self.assertIsNone(logical_processors_in_top_class([]))


if __name__ == "__main__":
    unittest.main()
