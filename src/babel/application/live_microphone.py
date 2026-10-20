from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from threading import Event, Lock, Thread
import queue
from typing import Callable

import numpy as np
import soxr

from babel.adapters.audio.windows.wasapi_microphone import (
    AudioBlock,
    InputDevice,
    WasapiMicrophoneCapture,
)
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
from babel.domain.types import AudioSource, TranscriptMessage, TranslationDirection


QUEUE_CAPACITY_BLOCKS = 96
ASR_CHUNK_SAMPLES = int(STREAM_SAMPLE_RATE * 0.16)
MAX_SPEAKER_AUDIO_SAMPLES = STREAM_SAMPLE_RATE * 4
SPEAKER_MODEL_FILENAME = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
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


class LiveMicrophoneSession:
    """In-memory session with independent Teams and microphone ASR streams."""

    def __init__(
        self,
        device: InputDevice,
        direction: TranslationDirection,
        models_dir: Path,
        local_user_name: str,
        recognizer_factory: Callable[[Path, Path], StreamingRecognizer] | None = None,
    ) -> None:
        if not local_user_name.strip():
            raise ValueError("Escribe el nombre que se mostrará para tu micrófono")
        self.device = device
        self.direction = direction
        self.models_dir = models_dir
        self.local_user_name = local_user_name.strip()
        self.events: queue.Queue[SessionEvent] = queue.Queue()
        self._microphone_audio_blocks: queue.Queue[AudioBlock] = queue.Queue(
            maxsize=QUEUE_CAPACITY_BLOCKS
        )
        self._teams_audio_blocks: queue.Queue[AudioBlock] = queue.Queue(maxsize=QUEUE_CAPACITY_BLOCKS)
        self._stop = Event()
        self._discard = Event()
        self._queue_overrun_reported: set[AudioSource] = set()
        self._teams_signal_below_asr_gate_reported = Event()
        self._teams_signal_at_asr_gate_reported = Event()
        self._recognizer_factory = recognizer_factory or NeMoStreamingRecognizer
        self._capture_threads: list[Thread] = []
        self._processing_threads: list[Thread] = []
        self._worker_thread = Thread(target=self._run, name="babel-live-session", daemon=True)
        self._translation_lock = Lock()

    def start(self) -> None:
        self._worker_thread.start()

    def stop_and_discard(self) -> None:
        self._discard.set()
        self._stop.set()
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
        try:
            runtime_home = resolve_runtime_home(self.models_dir)
            model_path = find_model_path(self.models_dir)
            mt_path = self.models_dir / "mt"
            speaker_path = self.models_dir / "speakers" / SPEAKER_MODEL_FILENAME
            if (
                runtime_home is None
                or model_path is None
                or not self._translation_models_exist(mt_path)
            ):
                self._publish(SessionEvent("models_missing"))
                return

            self._publish(SessionEvent("loading_models"))
            recognizer = self._recognizer_factory(runtime_home, model_path)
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
            teams_capture = TeamsProcessLoopbackCapture()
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
            self._processing_threads = [
                Thread(
                    target=self._consume_source,
                    args=(AudioSource.TEAMS, recognizer, translator, speaker_labeler),
                    name="babel-asr-teams",
                    daemon=True,
                ),
                Thread(
                    target=self._consume_source,
                    args=(AudioSource.LOCAL_MICROPHONE, recognizer, translator, None),
                    name="babel-asr-mic",
                    daemon=True,
                ),
            ]
            self._publish(SessionEvent("waiting_for_audio"))
            for thread in self._capture_threads + self._processing_threads:
                thread.start()
            self._stop.wait()
        except Exception:
            # Do not put local paths, audio, or recognized text into UI/log events.
            self._publish(SessionEvent("asr_error"))
            self._stop.set()
        finally:
            self._stop.set()
            self._clear_audio_queues()
            for thread in self._capture_threads + self._processing_threads:
                if thread.ident:
                    thread.join(timeout=3)
            if recognizer is not None:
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
        blocks = (
            self._teams_audio_blocks
            if source is AudioSource.TEAMS
            else self._microphone_audio_blocks
        )
        language_code = (
            "en-US"
            if self.direction is TranslationDirection.ENGLISH_TO_SPANISH
            else "es-ES"
        )
        stream = None
        resampler: soxr.ResampleStream | None = None
        resample_rate: tuple[int, int] | None = None
        pending_samples = np.empty(0, dtype=np.float32)
        speaker_audio: deque[np.ndarray] = deque()
        speaker_audio_samples = 0
        last_hypothesis = ""
        utterance_timestamp: float | None = None
        failure_stage = "initialize"
        try:
            stream = recognizer.open_stream(language_code)
            while not self._stop.is_set():
                try:
                    block = blocks.get(timeout=0.05)
                except queue.Empty:
                    continue

                if block.discontinuity:
                    failure_stage = "reinitialize"
                    if stream is not None:
                        stream.close()
                    stream = recognizer.open_stream(language_code)
                    pending_samples = np.empty(0, dtype=np.float32)
                    speaker_audio.clear()
                    speaker_audio_samples = 0
                    resampler = None
                    resample_rate = None
                    last_hypothesis = ""
                    utterance_timestamp = None
                    self._publish(SessionEvent("hypothesis_clear", source=source))

                failure_stage = "prepare_audio"
                mono = self._to_mono_float(block)
                rate_key = (block.sample_rate, block.channels)
                if resampler is None or resample_rate != rate_key:
                    resampler = soxr.ResampleStream(
                        block.sample_rate,
                        STREAM_SAMPLE_RATE,
                        num_channels=1,
                        dtype="float32",
                        quality="MQ",
                    )
                    resample_rate = rate_key
                    pending_samples = np.empty(0, dtype=np.float32)
                resampled = resampler.resample_chunk(mono, last=False)
                if resampled.size == 0:
                    continue
                pending_samples = np.concatenate((pending_samples, resampled))

                while pending_samples.size >= ASR_CHUNK_SAMPLES and not self._stop.is_set():
                    chunk = np.ascontiguousarray(pending_samples[:ASR_CHUNK_SAMPLES])
                    pending_samples = pending_samples[ASR_CHUNK_SAMPLES:]
                    rms = float(np.sqrt(np.mean(chunk * chunk)))
                    # The captured silence flag describes one small WASAPI packet,
                    # while this chunk may combine many packets in pending_samples.
                    above_asr_gate = rms >= MIN_VOICE_RMS
                    if source is AudioSource.TEAMS:
                        if above_asr_gate:
                            if not self._teams_signal_at_asr_gate_reported.is_set():
                                self._teams_signal_at_asr_gate_reported.set()
                                self._publish(
                                    SessionEvent(
                                        "teams_signal_at_asr_gate",
                                        source=AudioSource.TEAMS,
                                    )
                                )
                        elif rms > 0 and utterance_timestamp is None:
                            if not self._teams_signal_below_asr_gate_reported.is_set():
                                self._teams_signal_below_asr_gate_reported.set()
                                self._publish(
                                    SessionEvent(
                                        "teams_signal_below_asr_gate",
                                        source=AudioSource.TEAMS,
                                    )
                                )

                    if above_asr_gate:
                        if utterance_timestamp is None:
                            utterance_timestamp = block.timestamp
                        speaker_audio.append(chunk.copy())
                        speaker_audio_samples += chunk.size
                        while speaker_audio_samples > MAX_SPEAKER_AUDIO_SAMPLES and speaker_audio:
                            removed = speaker_audio.popleft()
                            speaker_audio_samples -= removed.size
                    elif utterance_timestamp is None:
                        # Avoid running ASR on idle/near-silent audio. Once speech
                        # starts, keep trailing silence flowing so NeMo can endpoint.
                        self._publish(
                            SessionEvent(
                                "audio_level",
                                source=source,
                                signal_rms=rms,
                                asr_submitted=False,
                            )
                        )
                        continue

                    failure_stage = "recognize"
                    results = stream.push(chunk, STREAM_SAMPLE_RATE)
                    if self._stop.is_set() or self._discard.is_set():
                        break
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
                            if result.is_final and last_hypothesis:
                                self._publish(SessionEvent("hypothesis_clear", source=source))
                                last_hypothesis = ""
                                speaker_audio.clear()
                                speaker_audio_samples = 0
                                utterance_timestamp = None
                            continue
                        if not result.is_final:
                            if text != last_hypothesis:
                                last_hypothesis = text
                                self._publish(
                                    SessionEvent(
                                        "hypothesis",
                                        source=source,
                                        hypothesis_text=text,
                                    )
                                )
                            continue

                        try:
                            with self._translation_lock:
                                translation = translator.translate(text, self.direction)
                        except Exception:
                            self._publish(SessionEvent("translation_error", source=source))
                            self._stop.set()
                            return
                        if self._stop.is_set() or self._discard.is_set():
                            break

                        speaker_label = None
                        if source is AudioSource.TEAMS:
                            speaker_label = UNKNOWN_SPEAKER
                            if speaker_labeler is not None and speaker_audio_samples:
                                try:
                                    audio_for_label = np.concatenate(tuple(speaker_audio))
                                    speaker_label = speaker_labeler.label(audio_for_label)
                                except Exception:
                                    speaker_label = UNKNOWN_SPEAKER

                        message = TranscriptMessage(
                            source=source,
                            original_text=text,
                            translated_text=translation,
                            timestamp=datetime.fromtimestamp(
                                utterance_timestamp or block.timestamp
                            ),
                            speaker_label=speaker_label,
                            local_user_name=(
                                self.local_user_name
                                if source is AudioSource.LOCAL_MICROPHONE
                                else None
                            ),
                        )
                        self._publish(SessionEvent("message", message=message, source=source))
                        self._publish(SessionEvent("hypothesis_clear", source=source))
                        last_hypothesis = ""
                        speaker_audio.clear()
                        speaker_audio_samples = 0
                        utterance_timestamp = None
        except Exception:
            self._publish(
                SessionEvent(
                    "asr_error",
                    source=source,
                    failure_stage=failure_stage,
                )
            )
            self._stop.set()
        finally:
            pending_samples = np.empty(0, dtype=np.float32)
            speaker_audio.clear()
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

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

    def _on_microphone_audio_block(self, block: AudioBlock) -> None:
        self._enqueue_audio_block(AudioSource.LOCAL_MICROPHONE, block)

    def _on_microphone_capture_error(self) -> None:
        self._publish(SessionEvent("capture_error", source=AudioSource.LOCAL_MICROPHONE))
        self._stop.set()

    def _on_teams_audio_block(self, block: AudioBlock) -> None:
        self._enqueue_audio_block(AudioSource.TEAMS, block)

    def _enqueue_audio_block(self, source: AudioSource, block: AudioBlock) -> None:
        blocks = (
            self._teams_audio_blocks
            if source is AudioSource.TEAMS
            else self._microphone_audio_blocks
        )
        try:
            blocks.put_nowait(block)
        except queue.Full:
            # Keep current audio and make the gap explicit so that only this source's
            # partial recognizer state is reset by its consumer.
            self._clear_queue(blocks)
            latest = block if block.discontinuity else replace(block, discontinuity=True)
            try:
                blocks.put_nowait(latest)
            except queue.Full:
                return
            if source not in self._queue_overrun_reported:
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

    @staticmethod
    def _translation_models_exist(mt_path: Path) -> bool:
        for direction in TranslationDirection:
            model_dir = mt_path / direction.model_slug
            if not all(
                path.is_file()
                for path in (
                    model_dir / "ct2" / "model.bin",
                    model_dir / "source.spm",
                    model_dir / "target.spm",
                )
            ):
                return False
        return True

    def _clear_audio_queues(self) -> None:
        for blocks in (self._microphone_audio_blocks, self._teams_audio_blocks):
            self._clear_queue(blocks)

    @staticmethod
    def _clear_queue(blocks: queue.Queue[AudioBlock]) -> None:
        while True:
            try:
                blocks.get_nowait()
            except queue.Empty:
                break

    def _clear_event_queue(self) -> None:
        while True:
            try:
                self.events.get_nowait()
            except queue.Empty:
                break
