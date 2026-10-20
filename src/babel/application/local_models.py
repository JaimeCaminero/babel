"""Local models loaded and warmed once per process, before a session starts.

The models hold no session data: ASR streams, voice clusters, audio and messages
stay inside each session and are discarded when it stops.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any, Callable

import numpy as np

from babel.adapters.asr.nemo_speech_cpp import (
    STREAM_SAMPLE_RATE,
    NeMoStreamingRecognizer,
    StreamingRecognizer,
    find_model_path,
    resolve_runtime_home,
)
from babel.adapters.speakers.sherpa_onnx_clusterer import (
    SherpaSpeakerLabeler,
    load_speaker_extractor,
)
from babel.adapters.translation.ctranslate2_marian import CTranslate2MarianTranslator
from babel.domain.types import TranslationDirection


SPEAKER_MODEL_FILENAME = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
WARMUP_SECONDS = 2.0
WARMUP_LANGUAGES = ("en-US", "es-ES")


class ModelsMissingError(RuntimeError):
    """The NeMo runtime, the ASR model or a translation model is not prepared."""


def translation_models_exist(mt_path: Path) -> bool:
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


@dataclass(frozen=True, slots=True)
class LocalModels:
    recognizer: StreamingRecognizer
    translator: Any
    speaker_extractor: Any | None = None

    def new_speaker_labeler(self) -> SherpaSpeakerLabeler | None:
        # Voice clusters are session data, so each session gets its own labeler.
        if self.speaker_extractor is None:
            return None
        return SherpaSpeakerLabeler(extractor=self.speaker_extractor)


def warm_up(recognizer: StreamingRecognizer, translator: Any, speaker_extractor: Any | None) -> None:
    """Runs every model once on synthetic noise so the first real chunk is not a cold start."""
    noise = (
        np.random.default_rng(0).standard_normal(int(STREAM_SAMPLE_RATE * WARMUP_SECONDS)) * 0.02
    ).astype(np.float32)
    chunk = int(STREAM_SAMPLE_RATE * 0.16)
    for language in WARMUP_LANGUAGES:
        stream = recognizer.open_stream(language)
        try:
            for offset in range(0, noise.size, chunk):
                stream.push(noise[offset : offset + chunk], STREAM_SAMPLE_RATE)
        finally:
            stream.close()
    translator.translate("Good morning.", TranslationDirection.ENGLISH_TO_SPANISH)
    translator.translate("Buenos días.", TranslationDirection.SPANISH_TO_ENGLISH)
    if speaker_extractor is not None:
        stream = speaker_extractor.create_stream()
        stream.accept_waveform(STREAM_SAMPLE_RATE, noise.tolist())
        stream.input_finished()
        speaker_extractor.compute(stream)


class ModelPreloader:
    """Loads and warms the local models in the background while the user prepares a session."""

    def __init__(
        self,
        models_dir: Path,
        *,
        recognizer_factory: Callable[[Path, Path], StreamingRecognizer] = NeMoStreamingRecognizer,
        translator_factory: Callable[[Path], Any] = CTranslate2MarianTranslator,
        speaker_extractor_factory: Callable[[Path], Any] = load_speaker_extractor,
    ) -> None:
        self.models_dir = models_dir
        self._recognizer_factory = recognizer_factory
        self._translator_factory = translator_factory
        self._speaker_extractor_factory = speaker_extractor_factory
        self._done = Event()
        self._lock = Lock()
        self._models: LocalModels | None = None
        self._error: BaseException | None = None
        self._closed = False
        self._thread = Thread(target=self._load, name="babel-model-preload", daemon=True)

    def start(self) -> None:
        self._thread.start()

    @property
    def status(self) -> str:
        if not self._done.is_set():
            return "loading"
        if isinstance(self._error, ModelsMissingError):
            return "missing"
        return "failed" if self._error is not None else "ready"

    def wait(self, stop_event: Event) -> LocalModels | None:
        """Blocks until the models are ready; returns None if ``stop_event`` is set first."""
        while not self._done.wait(0.05):
            if stop_event.is_set():
                return None
        if self._error is not None:
            raise self._error
        return self._models

    def close(self) -> None:
        with self._lock:
            self._closed = True
            models, self._models = self._models, None
        if models is not None:
            models.recognizer.close()

    def _load(self) -> None:
        recognizer: StreamingRecognizer | None = None
        try:
            runtime_home = resolve_runtime_home(self.models_dir)
            model_path = find_model_path(self.models_dir)
            mt_path = self.models_dir / "mt"
            if runtime_home is None or model_path is None or not translation_models_exist(mt_path):
                raise ModelsMissingError()
            recognizer = self._recognizer_factory(runtime_home, model_path)
            translator = self._translator_factory(mt_path)
            speaker_path = self.models_dir / "speakers" / SPEAKER_MODEL_FILENAME
            try:
                speaker_extractor = (
                    self._speaker_extractor_factory(speaker_path) if speaker_path.is_file() else None
                )
            except Exception:
                # Voice labels are an experimental fallback; ASR remains usable without them.
                speaker_extractor = None
            warm_up(recognizer, translator, speaker_extractor)
            with self._lock:
                if not self._closed:
                    self._models = LocalModels(recognizer, translator, speaker_extractor)
                    recognizer = None
        except BaseException as error:  # reported to the session that waits for the models
            self._error = error
        finally:
            if recognizer is not None:
                try:
                    recognizer.close()
                except Exception:
                    pass
            self._done.set()
