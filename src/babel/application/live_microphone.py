from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from threading import Condition, Event, Lock, Thread
from time import monotonic, time as wall_time
import queue
from typing import Callable, Iterable

import numpy as np
import soxr

from babel.adapters.audio.windows.wasapi_microphone import (
    AudioBlock,
    InputDevice,
    WasapiMicrophoneCapture,
)
from babel.adapters.audio.windows.output_loopback import OutputDevice, OutputLoopbackCapture
from babel.adapters.audio.windows.process_loopback import TeamsProcessLoopbackCapture
from babel.adapters.asr.nemo_speech_cpp import (
    STREAM_SAMPLE_RATE,
    NeMoStreamingRecognizer,
    StreamingRecognizer,
    find_model_path,
    resolve_runtime_home,
)
from babel.adapters.speakers.sherpa_onnx_clusterer import (
    UNKNOWN_SPEAKER,
    SherpaSpeakerLabeler,
)
from babel.adapters.translation.ctranslate2_marian import CTranslate2MarianTranslator
from babel.application.local_models import (
    SPEAKER_MODEL_FILENAME,
    ModelPreloader,
    ModelsMissingError,
    translation_models_exist,
)
from babel.application.asr_experiments import (
    AsrExperimentOptions,
    SecondPassMetrics,
    SignalDiagnostics,
    UtteranceAudioBuffer,
)
from babel.domain.types import AudioSource, TranscriptMessage, TranslationDirection


# Pending audio per source, measured in time so it does not depend on the capture block size.
QUEUE_CAPACITY_SECONDS = 10.0
ASR_CHUNK_SAMPLES = int(STREAM_SAMPLE_RATE * 0.16)
# Quiet chunks just before the gate opens usually hold the start of the first word.
PRE_ROLL_CHUNKS = 2
# Confirmed segments waiting for translation. When full, recognition waits, so the
# backlog moves to the audio queue, whose losses are reported.
FINALS_QUEUE_CAPACITY = 32
# Second-pass audio waiting in the post-processing queue is capped across sources.
MAX_PENDING_SECOND_PASS_AUDIO_SAMPLES = STREAM_SAMPLE_RATE * 30
# Pending audio that makes the view warn that a source is behind real time, and the
# level at which the warning is withdrawn (hysteresis avoids flicker).
BACKLOG_WARNING_SECONDS = 1.5
BACKLOG_CLEARED_SECONDS = 0.5
MAX_SPEAKER_AUDIO_SAMPLES = STREAM_SAMPLE_RATE * 4
MIN_VOICE_RMS = 0.008
MIN_MONO_TO_CHANNEL_RMS_RATIO = 0.25


@dataclass(frozen=True, slots=True)
class SessionEvent:
    kind: str
    message: TranscriptMessage | None = field(default=None, repr=False)
    source: AudioSource | None = None
    hypothesis_text: str | None = field(default=None, repr=False)
    failure_stage: str | None = None
    failure_code: int | None = None
    signal_rms: float | None = None
    asr_submitted: bool | None = None
    # Links the provisional text of one emission to its confirmed message.
    utterance_id: int | None = None
    translated_text: str | None = field(default=None, repr=False)
    participant_name: str | None = field(default=None, repr=False)


class AudioBlockQueue:
    """Pending audio for one source, bounded by duration.

    When it is full, the oldest pending blocks are dropped so that recent audio
    keeps flowing to the same recognizer stream.
    """

    def __init__(self, capacity_seconds: float) -> None:
        self.capacity_seconds = capacity_seconds
        self._blocks: deque[AudioBlock] = deque()
        self._seconds = 0.0
        self._condition = Condition()

    @staticmethod
    def duration(block: AudioBlock) -> float:
        if block.sample_rate <= 0:
            return 0.0
        return len(block.pcm_s16le) / (2 * max(block.channels, 1) * block.sample_rate)

    @property
    def pending_seconds(self) -> float:
        with self._condition:
            return self._seconds

    def put(self, block: AudioBlock) -> int:
        """Queues ``block`` and returns how many old blocks were dropped to make room."""
        with self._condition:
            self._blocks.append(block)
            self._seconds += self.duration(block)
            dropped = 0
            while self._seconds > self.capacity_seconds + 1e-9 and len(self._blocks) > 1:
                removed = self._pop()
                dropped += 1
                if removed.discontinuity:
                    # A capture gap must still reset the recognizer when its block is dropped.
                    self._blocks[0] = replace(self._blocks[0], discontinuity=True)
            self._condition.notify()
            return dropped

    def get(self, timeout: float | None = None) -> AudioBlock:
        with self._condition:
            if not self._condition.wait_for(lambda: bool(self._blocks), timeout):
                raise queue.Empty
            return self._pop()

    def get_nowait(self) -> AudioBlock:
        with self._condition:
            if not self._blocks:
                raise queue.Empty
            return self._pop()

    def empty(self) -> bool:
        with self._condition:
            return not self._blocks

    def clear(self) -> None:
        with self._condition:
            self._blocks.clear()
            self._seconds = 0.0

    def _pop(self) -> AudioBlock:
        block = self._blocks.popleft()
        self._seconds = self._seconds - self.duration(block) if self._blocks else 0.0
        return block


@dataclass(slots=True)
class _SourceState:
    """Recognition state of one source; nothing here is shared with the other source."""

    source: AudioSource
    blocks: AudioBlockQueue
    stream: object | None = None
    resampler: soxr.ResampleStream | None = None
    resample_rate: tuple[int, int] | None = None
    pending_samples: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float32))
    pre_roll: deque = field(default_factory=lambda: deque(maxlen=PRE_ROLL_CHUNKS))
    speaker_audio: deque = field(default_factory=deque)
    speaker_audio_samples: int = 0
    second_pass_audio: UtteranceAudioBuffer | None = None
    last_hypothesis: str = ""
    utterance_timestamp: float | None = None
    utterance_id: int = 1
    first_provisional_recorded: bool = False
    failure_stage: str = "initialize"
    behind: bool = False

    def end_utterance(self) -> None:
        self.last_hypothesis = ""
        self.speaker_audio.clear()
        self.speaker_audio_samples = 0
        self.utterance_timestamp = None
        self.utterance_id += 1
        self.first_provisional_recorded = False
        if self.second_pass_audio is not None:
            self.second_pass_audio.reset()

    def discard_audio(self) -> None:
        self.pending_samples = np.empty(0, dtype=np.float32)
        self.pre_roll.clear()
        self.speaker_audio.clear()
        self.speaker_audio_samples = 0
        if self.second_pass_audio is not None:
            self.second_pass_audio.reset()


@dataclass(frozen=True, slots=True)
class _FinalSegment:
    source: AudioSource
    text: str = field(repr=False)
    utterance_id: int
    timestamp: float
    speaker_audio: np.ndarray | None = field(default=None, repr=False)
    second_pass_audio: np.ndarray | None = field(default=None, repr=False)
    second_pass_queue_limited: bool = False


class _TranslationWork:
    """Work for the translation thread: confirmed segments first, then provisional text.

    Confirmed segments form a bounded FIFO. Only the latest provisional text per
    source is kept, so a slow translation skips stale hypotheses instead of queuing them.
    """

    def __init__(
        self,
        capacity: int,
        max_second_pass_samples: int = MAX_PENDING_SECOND_PASS_AUDIO_SAMPLES,
    ) -> None:
        self._capacity = capacity
        self._max_second_pass_samples = max_second_pass_samples
        self._pending_second_pass_samples = 0
        self._condition = Condition()
        self._finals: deque[_FinalSegment] = deque()
        self._hypotheses: dict[AudioSource, tuple[int, str]] = {}
        self._confirmed_through: dict[AudioSource, int] = {}
        self._closed = False

    @property
    def closed(self) -> bool:
        with self._condition:
            return self._closed

    def put_final(self, segment: _FinalSegment, stop: Event) -> None:
        """Waits while the FIFO is full, so recognition slows down instead of growing memory."""
        with self._condition:
            while len(self._finals) >= self._capacity and not self._closed and not stop.is_set():
                self._condition.wait(0.05)
            if self._closed or stop.is_set():
                return
            if segment.second_pass_audio is not None:
                samples = int(segment.second_pass_audio.size)
                if self._pending_second_pass_samples + samples > self._max_second_pass_samples:
                    segment = replace(
                        segment,
                        second_pass_audio=None,
                        second_pass_queue_limited=True,
                    )
                else:
                    self._pending_second_pass_samples += samples
            self._finals.append(segment)
            self._confirmed_through[segment.source] = segment.utterance_id
            pending = self._hypotheses.get(segment.source)
            if pending is not None and pending[0] <= segment.utterance_id:
                del self._hypotheses[segment.source]
            self._condition.notify_all()

    def put_hypothesis(self, source: AudioSource, utterance_id: int, text: str) -> None:
        with self._condition:
            self._hypotheses[source] = (utterance_id, text)
            self._condition.notify_all()

    def is_confirmed(self, source: AudioSource, utterance_id: int) -> bool:
        with self._condition:
            return self._confirmed_through.get(source, 0) >= utterance_id

    def take(self, timeout: float) -> _FinalSegment | tuple[AudioSource, int, str] | None:
        with self._condition:
            if not (self._finals or self._hypotheses or self._closed):
                self._condition.wait(timeout)
            if self._finals:
                segment = self._finals.popleft()
                if segment.second_pass_audio is not None:
                    self._pending_second_pass_samples = max(
                        0,
                        self._pending_second_pass_samples
                        - int(segment.second_pass_audio.size),
                    )
                self._condition.notify_all()
                return segment
            if self._hypotheses:
                source = next(iter(self._hypotheses))
                utterance_id, text = self._hypotheses.pop(source)
                return source, utterance_id, text
            return None

    def close(self, *, discard: bool = False) -> None:
        with self._condition:
            if discard:
                self._finals.clear()
                self._hypotheses.clear()
                self._pending_second_pass_samples = 0
            self._closed = True
            self._condition.notify_all()


class LiveMicrophoneSession:
    """In-memory session with independent Teams and microphone ASR streams."""

    def __init__(
        self,
        device: InputDevice,
        direction: TranslationDirection,
        models_dir: Path,
        local_user_name: str,
        recognizer_factory: Callable[[Path, Path], StreamingRecognizer] | None = None,
        model_preloader: ModelPreloader | None = None,
        output_device: OutputDevice | None = None,
        remote_participant_name: Callable[[], str | None] | None = None,
        asr_experiments: AsrExperimentOptions | None = None,
    ) -> None:
        if not local_user_name.strip():
            raise ValueError("Escribe el nombre que se mostrará para tu micrófono")
        self.device = device
        # With an output device, the remote source is everything that device plays
        # (user decision of 2026-10-20); without one, process-loopback of Teams.
        self.output_device = output_device
        # Name of the other person in a 1:1 call, when the platform can tell it.
        self._remote_participant_name = remote_participant_name
        self._announced_participant: str | None = None
        self.direction = direction
        self.models_dir = models_dir
        self.local_user_name = local_user_name.strip()
        self.asr_experiments = asr_experiments or AsrExperimentOptions()
        self._signal_diagnostics = (
            SignalDiagnostics() if self.asr_experiments.diagnose_signal else None
        )
        self._pipeline_metrics = (
            SecondPassMetrics()
            if self.asr_experiments.diagnose_signal or self.asr_experiments.second_pass
            else None
        )
        self._second_pass_metrics = (
            self._pipeline_metrics if self.asr_experiments.second_pass else None
        )
        self.events: queue.Queue[SessionEvent] = queue.Queue()
        self._microphone_audio_blocks = AudioBlockQueue(QUEUE_CAPACITY_SECONDS)
        self._teams_audio_blocks = AudioBlockQueue(QUEUE_CAPACITY_SECONDS)
        self._audio_available = Event()
        self._stop = Event()
        self._discard = Event()
        self._queue_overrun_reported: set[AudioSource] = set()
        self._teams_signal_below_asr_gate_reported = Event()
        self._teams_signal_at_asr_gate_reported = Event()
        self._recognizer_factory = recognizer_factory or NeMoStreamingRecognizer
        self._model_preloader = model_preloader
        self._capture_threads: list[Thread] = []
        self._processing_threads: list[Thread] = []
        self._worker_thread = Thread(target=self._run, name="babel-live-session", daemon=True)
        self._translation_lock = Lock()

    @property
    def asr_experiment_metrics(self) -> dict[str, object]:
        """Returns aggregate-only opt-in metrics; no audio or transcript is retained here."""

        return {
            "signal": self._signal_diagnostics.snapshot() if self._signal_diagnostics else None,
            "pipeline_latency": self._pipeline_metrics.latency_snapshot()
            if self._pipeline_metrics
            else None,
            "second_pass": self._second_pass_metrics.snapshot()
            if self._second_pass_metrics
            else None,
        }

    @property
    def _language_code(self) -> str:
        return "en-US" if self.direction is TranslationDirection.ENGLISH_TO_SPANISH else "es-ES"

    def start(self) -> None:
        self._worker_thread.start()

    def stop_and_discard(self) -> None:
        self._discard.set()
        self._stop.set()
        self._audio_available.set()
        self.local_user_name = ""
        self._clear_audio_queues()
        self._clear_event_queue()

    def wait_until_stopped(self, timeout: float | None = None) -> bool:
        if not self._worker_thread.ident:
            return True
        self._worker_thread.join(timeout)
        return not self._worker_thread.is_alive()

    def _publish(self, event: SessionEvent) -> None:
        if not self._discard.is_set():
            self.events.put(event)

    def _run(self) -> None:
        recognizer: StreamingRecognizer | None = None
        owns_recognizer = False
        try:
            if self._model_preloader is not None:
                if self._model_preloader.status == "loading":
                    self._publish(SessionEvent("loading_models"))
                models = self._model_preloader.wait(self._stop)
                if models is None:
                    return
                recognizer = models.recognizer
                translator = models.translator
                speaker_labeler = models.new_speaker_labeler()
            else:
                runtime_home = resolve_runtime_home(self.models_dir)
                model_path = find_model_path(self.models_dir)
                mt_path = self.models_dir / "mt"
                speaker_path = self.models_dir / "speakers" / SPEAKER_MODEL_FILENAME
                if runtime_home is None or model_path is None or not translation_models_exist(mt_path):
                    raise ModelsMissingError()

                self._publish(SessionEvent("loading_models"))
                recognizer = self._recognizer_factory(runtime_home, model_path)
                owns_recognizer = True
                translator = CTranslate2MarianTranslator(mt_path)
                try:
                    speaker_labeler = (
                        SherpaSpeakerLabeler(speaker_path) if speaker_path.is_file() else None
                    )
                except Exception:
                    # Voice labels are an experimental fallback; ASR remains usable.
                    speaker_labeler = None

            microphone_capture = WasapiMicrophoneCapture(
                self.device, self._on_microphone_audio_block, self._stop
            )
            teams_capture = (
                OutputLoopbackCapture(self.output_device)
                if self.output_device is not None
                else TeamsProcessLoopbackCapture()
            )
            self._capture_threads = [
                Thread(
                    target=microphone_capture.run,
                    args=(
                        lambda: self._publish(SessionEvent("capturing_microphone")),
                        self._on_microphone_capture_error,
                    ),
                    name="babel-wasapi-mic",
                    daemon=True,
                ),
                Thread(
                    target=teams_capture.run,
                    args=(
                        self._stop,
                        lambda: self._publish(SessionEvent("capturing_teams")),
                        self._on_teams_audio_block,
                        self._on_teams_capture_error,
                    ),
                    name="babel-teams-process-loopback",
                    daemon=True,
                ),
            ]
            # One ASR thread serves both sources in turn: two native thread teams
            # running at once compete for the same cores and are slower overall.
            self._processing_threads = [
                Thread(
                    target=self._run_pipeline,
                    args=(recognizer, translator, speaker_labeler),
                    name="babel-asr",
                    daemon=True,
                ),
            ]
            self._publish(SessionEvent("waiting_for_audio"))
            for thread in self._capture_threads + self._processing_threads:
                thread.start()
            self._stop.wait()
        except ModelsMissingError:
            self._publish(SessionEvent("models_missing"))
        except Exception:
            # Do not put local paths, audio, or recognized text into UI/log events.
            self._publish(SessionEvent("asr_error"))
        finally:
            self._stop.set()
            self._audio_available.set()
            self._clear_audio_queues()
            for thread in self._capture_threads + self._processing_threads:
                if thread.ident:
                    thread.join(timeout=3)
            if recognizer is not None and owns_recognizer:
                try:
                    recognizer.close()
                except Exception:
                    pass
            self.local_user_name = ""
            self.events.put(SessionEvent("stopped"))

    def _consume_source(
        self,
        source: AudioSource,
        recognizer: StreamingRecognizer,
        translator: CTranslate2MarianTranslator,
        speaker_labeler: SherpaSpeakerLabeler | None,
    ) -> None:
        """Runs the pipeline for a single source."""
        self._run_pipeline(recognizer, translator, speaker_labeler, sources=(source,))

    def _run_pipeline(
        self,
        recognizer: StreamingRecognizer,
        translator: CTranslate2MarianTranslator,
        speaker_labeler: SherpaSpeakerLabeler | None,
        sources: Iterable[AudioSource] = (AudioSource.TEAMS, AudioSource.LOCAL_MICROPHONE),
    ) -> None:
        """Recognizes the given sources in turn on this thread; translation runs on another."""
        work = _TranslationWork(FINALS_QUEUE_CAPACITY)
        post_processor = Thread(
            target=self._post_process,
            args=(work, translator, speaker_labeler, recognizer),
            name="babel-postprocess",
            daemon=True,
        )
        post_processor.start()
        states = [
            _SourceState(
                source,
                self._queue_for(source),
                second_pass_audio=(
                    UtteranceAudioBuffer(
                        int(
                            STREAM_SAMPLE_RATE
                            * self.asr_experiments.max_second_pass_seconds
                        )
                    )
                    if self.asr_experiments.second_pass
                    else None
                ),
            )
            for source in sources
        ]
        current: _SourceState | None = None
        try:
            for current in states:
                current.stream = recognizer.open_stream(self._language_code)
            while not self._stop.is_set():
                self._audio_available.clear()
                progressed = False
                for current in states:
                    try:
                        block = current.blocks.get_nowait()
                    except queue.Empty:
                        continue
                    progressed = True
                    self._process_block(current, block, recognizer, work)
                    self._report_backlog(current)
                    if self._stop.is_set():
                        break
                if not progressed:
                    self._audio_available.wait(0.05)
        except Exception:
            self._publish(
                SessionEvent(
                    "asr_error",
                    source=current.source if current is not None else None,
                    failure_stage=current.failure_stage if current is not None else "initialize",
                )
            )
            self._stop.set()
        finally:
            self._stop.set()
            work.close(discard=True)
            for state in states:
                state.discard_audio()
                if state.stream is not None:
                    try:
                        state.stream.close()
                    except Exception:
                        pass
            post_processor.join(timeout=3)

    def _report_backlog(self, state: _SourceState) -> None:
        pending = state.blocks.pending_seconds
        if not state.behind and pending >= BACKLOG_WARNING_SECONDS:
            state.behind = True
            self._publish(SessionEvent("audio_backlog", source=state.source))
        elif state.behind and pending <= BACKLOG_CLEARED_SECONDS:
            state.behind = False
            self._publish(SessionEvent("audio_backlog_cleared", source=state.source))

    def _process_block(
        self,
        state: _SourceState,
        block: AudioBlock,
        recognizer: StreamingRecognizer,
        work: _TranslationWork,
    ) -> None:
        source = state.source
        if block.discontinuity:
            state.failure_stage = "reinitialize"
            if state.stream is not None:
                state.stream.close()
            state.stream = recognizer.open_stream(self._language_code)
            state.discard_audio()
            state.resampler = None
            state.resample_rate = None
            self._publish(
                SessionEvent("hypothesis_clear", source=source, utterance_id=state.utterance_id)
            )
            state.end_utterance()

        state.failure_stage = "prepare_audio"
        mono = self._to_mono_float(block)
        if self._signal_diagnostics is not None:
            self._signal_diagnostics.record_downmix(source.value, mono)
        rate_key = (block.sample_rate, block.channels)
        if state.resampler is None or state.resample_rate != rate_key:
            state.resampler = soxr.ResampleStream(
                block.sample_rate,
                STREAM_SAMPLE_RATE,
                num_channels=1,
                dtype="float32",
                quality="MQ",
            )
            state.resample_rate = rate_key
            state.pending_samples = np.empty(0, dtype=np.float32)
        resampled = state.resampler.resample_chunk(mono, last=False)
        if resampled.size == 0:
            return
        state.pending_samples = np.concatenate((state.pending_samples, resampled))

        while state.pending_samples.size >= ASR_CHUNK_SAMPLES and not self._stop.is_set():
            chunk = np.ascontiguousarray(state.pending_samples[:ASR_CHUNK_SAMPLES])
            state.pending_samples = state.pending_samples[ASR_CHUNK_SAMPLES:]
            rms = float(np.sqrt(np.mean(chunk * chunk)))
            # The captured silence flag describes one small WASAPI packet,
            # while this chunk may combine many packets in pending_samples.
            above_asr_gate = rms >= MIN_VOICE_RMS
            gate_skipped = not above_asr_gate and state.utterance_timestamp is None
            if self._signal_diagnostics is not None:
                self._signal_diagnostics.record_gate_chunk(
                    source.value,
                    below_gate=not above_asr_gate,
                    skipped_by_gate=gate_skipped,
                )
            if source is AudioSource.TEAMS:
                if above_asr_gate:
                    if not self._teams_signal_at_asr_gate_reported.is_set():
                        self._teams_signal_at_asr_gate_reported.set()
                        self._publish(
                            SessionEvent("teams_signal_at_asr_gate", source=AudioSource.TEAMS)
                        )
                elif rms > 0 and state.utterance_timestamp is None:
                    if not self._teams_signal_below_asr_gate_reported.is_set():
                        self._teams_signal_below_asr_gate_reported.set()
                        self._publish(
                            SessionEvent("teams_signal_below_asr_gate", source=AudioSource.TEAMS)
                        )

            samples_for_asr = chunk
            if above_asr_gate:
                if state.utterance_timestamp is None:
                    state.utterance_timestamp = block.timestamp
                    state.first_provisional_recorded = False
                    if state.pre_roll:
                        pre_roll_chunks = len(state.pre_roll)
                        pre_roll_samples = sum(int(item.size) for item in state.pre_roll)
                        if self._signal_diagnostics is not None:
                            self._signal_diagnostics.record_pre_roll(
                                source.value,
                                chunks=pre_roll_chunks,
                                samples=pre_roll_samples,
                            )
                        samples_for_asr = np.concatenate((*state.pre_roll, chunk))
                        state.pre_roll.clear()
                state.speaker_audio.append(chunk.copy())
                state.speaker_audio_samples += chunk.size
                while state.speaker_audio_samples > MAX_SPEAKER_AUDIO_SAMPLES and state.speaker_audio:
                    removed = state.speaker_audio.popleft()
                    state.speaker_audio_samples -= removed.size
            elif state.utterance_timestamp is None:
                # Avoid running ASR on idle/near-silent audio, but remember the last
                # chunks so the start of the first word reaches ASR once the gate opens.
                # Once speech starts, keep trailing silence flowing so NeMo can endpoint.
                state.pre_roll.append(chunk)
                self._publish(
                    SessionEvent(
                        "audio_level",
                        source=source,
                        signal_rms=rms,
                        asr_submitted=False,
                    )
                )
                continue

            state.failure_stage = "recognize"
            if state.second_pass_audio is not None:
                state.second_pass_audio.append(samples_for_asr)
            results = state.stream.push(samples_for_asr, STREAM_SAMPLE_RATE)
            if self._stop.is_set() or self._discard.is_set():
                return
            self._publish(
                SessionEvent(
                    "audio_level",
                    source=source,
                    signal_rms=rms,
                    asr_submitted=True,
                )
            )
            for result in results:
                text = result.text.strip()
                if not text:
                    if result.is_final:
                        # A final without text closes the emission, so the gate applies again.
                        if state.last_hypothesis:
                            self._publish(
                                SessionEvent(
                                    "hypothesis_clear",
                                    source=source,
                                    utterance_id=state.utterance_id,
                                )
                            )
                        state.end_utterance()
                    continue
                if not result.is_final:
                    if text != state.last_hypothesis:
                        state.last_hypothesis = text
                        if (
                            not state.first_provisional_recorded
                            and self._pipeline_metrics is not None
                            and state.utterance_timestamp is not None
                        ):
                            self._pipeline_metrics.record_provisional_latency(
                                (wall_time() - state.utterance_timestamp) * 1000.0,
                                source_and_language=f"{source.value}/{self.direction.value}",
                            )
                            state.first_provisional_recorded = True
                        self._publish(
                            SessionEvent(
                                "hypothesis",
                                source=source,
                                hypothesis_text=text,
                                utterance_id=state.utterance_id,
                            )
                        )
                        work.put_hypothesis(source, state.utterance_id, text)
                    continue

                speaker_audio = (
                    np.concatenate(tuple(state.speaker_audio))
                    if source is AudioSource.TEAMS and state.speaker_audio_samples
                    else None
                )
                second_pass_audio = self._take_second_pass_audio(state)
                work.put_final(
                    _FinalSegment(
                        source=source,
                        text=text,
                        utterance_id=state.utterance_id,
                        timestamp=state.utterance_timestamp or block.timestamp,
                        speaker_audio=speaker_audio,
                        second_pass_audio=second_pass_audio,
                    ),
                    self._stop,
                )
                state.end_utterance()

    def _take_second_pass_audio(self, state: _SourceState) -> np.ndarray | None:
        metrics = self._second_pass_metrics
        buffer = state.second_pass_audio
        if metrics is None or buffer is None:
            return None
        if buffer.overflowed:
            metrics.record(
                "buffer_overflows",
                source_and_language=f"{state.source.value}/{self.direction.value}",
            )
            return None
        samples = buffer.take()
        if samples is None:
            metrics.record(
                "unavailable",
                source_and_language=f"{state.source.value}/{self.direction.value}",
            )
            return None
        return samples

    def _second_pass_final(
        self,
        recognizer: StreamingRecognizer | None,
        streaming_text: str,
        samples: np.ndarray,
        source_and_language: str | None = None,
    ) -> str:
        metrics = self._second_pass_metrics
        if metrics is None:
            return streaming_text
        recognize_f32 = getattr(recognizer, "recognize_f32", None)
        if not callable(recognize_f32):
            metrics.record("unavailable", source_and_language=source_and_language)
            return streaming_text
        started = monotonic()
        try:
            candidate = recognize_f32(samples, self._language_code, STREAM_SAMPLE_RATE)
        except Exception:
            metrics.record(
                "error",
                latency_ms=(monotonic() - started) * 1000.0,
                source_and_language=source_and_language,
            )
            return streaming_text
        finally:
            del samples
        final_text = candidate.strip() if isinstance(candidate, str) else ""
        elapsed_ms = (monotonic() - started) * 1000.0
        if not final_text:
            metrics.record(
                "empty_results",
                latency_ms=elapsed_ms,
                source_and_language=source_and_language,
            )
            return streaming_text
        metrics.record(
            "used", latency_ms=elapsed_ms, source_and_language=source_and_language
        )
        return final_text

    def _post_process(
        self,
        work: _TranslationWork,
        translator: CTranslate2MarianTranslator,
        speaker_labeler: SherpaSpeakerLabeler | None,
        recognizer: StreamingRecognizer | None = None,
    ) -> None:
        """Translates off the recognition thread: confirmed text in order, then provisional text."""
        self._current_participant()  # name the remote cards before the first speech arrives
        while not (self._stop.is_set() or self._discard.is_set()):
            item = work.take(timeout=0.05)
            if item is None:
                if work.closed:
                    return
                continue
            confirmed = isinstance(item, _FinalSegment)
            if confirmed:
                source_and_language = f"{item.source.value}/{self.direction.value}"
                if item.second_pass_queue_limited and self._second_pass_metrics is not None:
                    self._second_pass_metrics.record(
                        "pending_queue_limits", source_and_language=source_and_language
                    )
                if item.second_pass_audio is not None:
                    text = item.text
                    try:
                        text = self._second_pass_final(
                            recognizer,
                            item.text,
                            item.second_pass_audio,
                            source_and_language,
                        )
                    finally:
                        item = replace(
                            item,
                            text=text,
                            second_pass_audio=None,
                        )
                else:
                    text = item.text
            else:
                text = item[2]
            source = item.source if confirmed else item[0]
            try:
                with self._translation_lock:
                    translation = translator.translate(text, self.direction)
            except Exception:
                if not confirmed:
                    # Provisional text is disposable; its confirmed version is translated again.
                    continue
                self._publish(SessionEvent("translation_error", source=source))
                self._stop.set()
                self._audio_available.set()
                return
            if self._stop.is_set() or self._discard.is_set():
                return
            if isinstance(item, _FinalSegment):
                if self._pipeline_metrics is not None:
                    self._pipeline_metrics.record_translation_latency(
                        (wall_time() - item.timestamp) * 1000.0,
                        source_and_language=f"{item.source.value}/{self.direction.value}",
                    )
                self._publish_message(item, translation, speaker_labeler)
                continue
            _, utterance_id, _ = item
            if source is AudioSource.TEAMS:
                self._current_participant()  # names the provisional card before the first message
            # The confirmed message replaces the card; a late provisional translation would be stale.
            if not work.is_confirmed(source, utterance_id):
                self._publish(
                    SessionEvent(
                        "hypothesis_translation",
                        source=source,
                        translated_text=translation,
                        utterance_id=utterance_id,
                    )
                )

    def _current_participant(self) -> str | None:
        """Reads the 1:1 call participant and announces changes to the view."""
        if self._remote_participant_name is None:
            return None
        try:
            name = self._remote_participant_name()
        except Exception:
            name = None
        if name != self._announced_participant:
            self._announced_participant = name
            self._publish(SessionEvent("remote_participant", participant_name=name))
        return name

    def _publish_message(
        self,
        segment: _FinalSegment,
        translation: str,
        speaker_labeler: SherpaSpeakerLabeler | None,
    ) -> None:
        speaker_label = None
        participant_name = (
            self._current_participant() if segment.source is AudioSource.TEAMS else None
        )
        if segment.source is AudioSource.TEAMS and participant_name is None:
            speaker_label = UNKNOWN_SPEAKER
            if speaker_labeler is not None and segment.speaker_audio is not None:
                try:
                    speaker_label = speaker_labeler.label(segment.speaker_audio)
                except Exception:
                    speaker_label = UNKNOWN_SPEAKER
        if self._stop.is_set() or self._discard.is_set():
            return

        message = TranscriptMessage(
            source=segment.source,
            original_text=segment.text,
            translated_text=translation,
            timestamp=datetime.fromtimestamp(segment.timestamp),
            participant_name=participant_name,
            speaker_label=speaker_label,
            local_user_name=(
                self.local_user_name
                if segment.source is AudioSource.LOCAL_MICROPHONE
                else None
            ),
        )
        self._publish(
            SessionEvent(
                "message",
                message=message,
                source=segment.source,
                utterance_id=segment.utterance_id,
            )
        )

    @staticmethod
    def _to_mono_float(block: AudioBlock) -> np.ndarray:
        samples = np.frombuffer(block.pcm_s16le, dtype=np.int16)
        if block.channels > 1:
            channel_samples = samples.reshape(-1, block.channels).astype(np.float32)
            channel_rms = np.sqrt(np.mean(channel_samples * channel_samples, axis=0))
            mono = channel_samples.mean(axis=1)
            mono_rms = float(np.sqrt(np.mean(mono * mono)))
            strongest_channel = int(np.argmax(channel_rms))
            strongest_rms = float(channel_rms[strongest_channel])
            # Averaging stereo channels can erase a centered voice when a driver
            # presents the channels with opposite polarity. Fall back to the
            # stronger channel only when the mono mix loses most of its energy.
            samples = (
                channel_samples[:, strongest_channel]
                if strongest_rms > 0
                and mono_rms < strongest_rms * MIN_MONO_TO_CHANNEL_RMS_RATIO
                else mono
            )
        else:
            samples = samples.astype(np.float32)
        samples /= 32768.0
        return samples

    def _queue_for(self, source: AudioSource) -> AudioBlockQueue:
        return self._teams_audio_blocks if source is AudioSource.TEAMS else self._microphone_audio_blocks

    def _on_microphone_audio_block(self, block: AudioBlock) -> None:
        self._enqueue_audio_block(AudioSource.LOCAL_MICROPHONE, block)

    def _on_microphone_capture_error(self) -> None:
        self._publish(SessionEvent("capture_error", source=AudioSource.LOCAL_MICROPHONE))
        self._stop.set()

    def _on_teams_audio_block(self, block: AudioBlock) -> None:
        self._enqueue_audio_block(AudioSource.TEAMS, block)

    def _enqueue_audio_block(self, source: AudioSource, block: AudioBlock) -> None:
        # Dropping the oldest pending audio keeps the recognizer stream and the
        # session alive; the loss is made visible instead of silent.
        diagnostics = self._signal_diagnostics
        if diagnostics is not None:
            diagnostics.record_block(
                source.value,
                block.pcm_s16le,
                channels=block.channels,
                discontinuity=block.discontinuity,
            )
        dropped = self._queue_for(source).put(block)
        if diagnostics is not None and dropped:
            diagnostics.record_overrun(source.value, dropped_blocks=dropped)
        self._audio_available.set()
        if dropped and source not in self._queue_overrun_reported:
            self._queue_overrun_reported.add(source)
            self._publish(SessionEvent("audio_queue_overrun", source=source))

    def _on_teams_capture_error(
        self,
        failure_stage: str = "read_audio",
        failure_code: int | None = None,
    ) -> None:
        self._publish(
            SessionEvent(
                "teams_capture_error",
                source=AudioSource.TEAMS,
                failure_stage=failure_stage,
                failure_code=failure_code,
            )
        )
        self._stop.set()

    def _clear_audio_queues(self) -> None:
        for blocks in (self._microphone_audio_blocks, self._teams_audio_blocks):
            blocks.clear()

    def _clear_event_queue(self) -> None:
        while True:
            try:
                self.events.get_nowait()
            except queue.Empty:
                break
