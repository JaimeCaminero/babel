from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np


MODEL_ID = "nvidia/nemotron-3.5-asr-streaming-0.6b"
MODEL_GLOB = "asr/nemo-speech/nvidia/nemotron-3.5-asr-streaming-0.6b/**/*.gguf"
STREAM_CHUNK_SECONDS = 0.16
STREAM_SAMPLE_RATE = 16000
# Encoder look-ahead frames: 1 gives a 160 ms step, the lowest latency measured on
# 2026-10-20. 0 (80 ms) cost more CPU than 1 and lost Spanish punctuation; 3 (320 ms)
# halves CPU but adds 160 ms, needed only if two voices overlap for long on battery.
RNNT_RIGHT_CONTEXT = 1
# Silence that closes a sentence. 300 ms delivered the final translation ~0.5 s sooner
# than 800 ms; hesitations of 250 ms or more then split one sentence into several messages.
ENDPOINT_SILENCE_MS = 300


@dataclass(frozen=True, slots=True)
class NeMoRuntimeOptions:
    """Opt-in startup settings; the defaults remain the presentation baseline."""

    rnnt_right_context: int = RNNT_RIGHT_CONTEXT
    endpoint_silence_ms: int = ENDPOINT_SILENCE_MS

    def __post_init__(self) -> None:
        if self.rnnt_right_context not in {1, 3, 6}:
            raise ValueError("El contexto RNNT de experimento debe ser 1, 3 o 6")
        if self.endpoint_silence_ms not in {300, 800}:
            raise ValueError("El endpointing de experimento debe ser 300 o 800 ms")

    @classmethod
    def experiment_matrix(cls) -> tuple[NeMoRuntimeOptions, ...]:
        return tuple(
            cls(rnnt_right_context=context, endpoint_silence_ms=endpoint)
            for context in (1, 3, 6)
            for endpoint in (300, 800)
        )


class AsrRuntimeError(RuntimeError):
    """A local runtime or model required for streaming ASR is unavailable."""


class StreamResult(Protocol):
    text: str
    is_final: bool
    audio_processed: float


class StreamingStream(Protocol):
    def push(self, samples: np.ndarray, sample_rate: int = STREAM_SAMPLE_RATE) -> list[StreamResult]: ...

    def close(self) -> None: ...


class StreamingRecognizer(Protocol):
    def open_stream(self, language_code: str) -> StreamingStream: ...

    def close(self) -> None: ...


class OfflineRecognizer(Protocol):
    def recognize_f32(
        self,
        samples: np.ndarray,
        language_code: str,
        sample_rate: int = STREAM_SAMPLE_RATE,
    ) -> str: ...


class _BackendConfig(ctypes.Structure):
    _fields_ = [("size", ctypes.c_size_t), ("gpu", ctypes.c_int32)]


class _ModelConfig(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("path", ctypes.c_char_p),
        ("name", ctypes.c_char_p),
    ]


class _StreamingConfig(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("chunk_size", ctypes.c_float),
        ("ctc_left_padding", ctypes.c_float),
        ("ctc_right_padding", ctypes.c_float),
        ("rnnt_right_context", ctypes.c_int32),
    ]


class _EndpointingConfig(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("enable", ctypes.c_bool),
        ("vad_based", ctypes.c_bool),
        ("stop_history_eou_ms", ctypes.c_int32),
    ]


class _RecognizerConfig(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("backend", ctypes.POINTER(_BackendConfig)),
        ("model", ctypes.POINTER(_ModelConfig)),
        ("streaming", ctypes.POINTER(_StreamingConfig)),
        ("decoder", ctypes.c_void_p),
        ("vad", ctypes.c_void_p),
        ("endpointing", ctypes.POINTER(_EndpointingConfig)),
        ("postproc", ctypes.c_void_p),
        ("diar", ctypes.c_void_p),
        ("batching", ctypes.c_void_p),
    ]


class _SpeechContext(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("phrases", ctypes.POINTER(ctypes.c_char_p)),
        ("phrase_count", ctypes.c_size_t),
        ("boost", ctypes.c_float),
    ]


class _RecognitionOptions(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("request_id", ctypes.c_char_p),
        ("language_code", ctypes.c_char_p),
        ("interim_results", ctypes.c_bool),
        ("enable_word_time_offsets", ctypes.c_bool),
        ("enable_automatic_punctuation", ctypes.c_bool),
        ("verbatim_transcripts", ctypes.c_bool),
        ("profanity_filter", ctypes.c_bool),
        ("stop_history_eou_ms", ctypes.c_int32),
        ("speech_contexts", ctypes.POINTER(_SpeechContext)),
        ("speech_context_count", ctypes.c_size_t),
        ("max_alternatives", ctypes.c_int32),
        ("enable_speaker_diarization", ctypes.c_bool),
        ("max_speaker_count", ctypes.c_int32),
    ]


class _NativeResult:
    def __init__(self, text: str, is_final: bool, audio_processed: float) -> None:
        self.text = text
        self.is_final = is_final
        self.audio_processed = audio_processed


def resolve_runtime_home(models_dir: Path) -> Path | None:
    candidates: list[Path] = []
    configured = os.environ.get("BABEL_NEMO_SPEECH_HOME")
    if configured:
        candidates.append(Path(configured))
    candidates.append(models_dir.parent / ".toolcache" / "NeMoSpeech")
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Programs" / "NeMoSpeech")
    for candidate in candidates:
        if (candidate / "bin" / "nemo_speech_asr_c.dll").is_file():
            return candidate
    return None


def find_model_path(models_dir: Path) -> Path | None:
    matches = sorted(models_dir.glob(MODEL_GLOB))
    return matches[0] if matches else None


class _CAbi:
    def __init__(self, dll_path: Path) -> None:
        try:
            resolved_dll = dll_path.resolve()
            self._dll_directory = os.add_dll_directory(str(resolved_dll.parent))
            # The SDK header exposes a plain C ABI (cdecl on Windows).
            self._dll = ctypes.CDLL(str(resolved_dll))
        except (AttributeError, OSError) as exc:
            raise AsrRuntimeError("No se pudo cargar el runtime local NeMo-Speech") from exc
        self._declare_signatures()

    def _declare_signatures(self) -> None:
        dll = self._dll
        self._recognize_f32 = getattr(dll, "nemo_speech_asr_recognize_f32", None)
        if self._recognize_f32 is not None:
            self._recognize_f32.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_RecognitionOptions),
                ctypes.POINTER(ctypes.c_float),
                ctypes.c_size_t,
                ctypes.c_int32,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            self._recognize_f32.restype = ctypes.c_int
        dll.nemo_speech_asr_create.argtypes = [
            ctypes.POINTER(_RecognizerConfig),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        dll.nemo_speech_asr_create.restype = ctypes.c_int
        dll.nemo_speech_asr_destroy.argtypes = [ctypes.c_void_p]
        dll.nemo_speech_asr_destroy.restype = None
        dll.nemo_speech_asr_recognition_options_default.argtypes = []
        dll.nemo_speech_asr_recognition_options_default.restype = _RecognitionOptions
        dll.nemo_speech_asr_streaming_recognize.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_RecognitionOptions),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        dll.nemo_speech_asr_streaming_recognize.restype = ctypes.c_int
        dll.nemo_speech_asr_stream_push_f32.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_size_t,
            ctypes.c_int32,
        ]
        dll.nemo_speech_asr_stream_push_f32.restype = ctypes.c_int
        dll.nemo_speech_asr_stream_next.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        dll.nemo_speech_asr_stream_next.restype = ctypes.c_int
        dll.nemo_speech_asr_stream_close.argtypes = [ctypes.c_void_p]
        dll.nemo_speech_asr_stream_close.restype = None
        dll.nemo_speech_asr_result_is_final.argtypes = [ctypes.c_void_p]
        dll.nemo_speech_asr_result_is_final.restype = ctypes.c_bool
        dll.nemo_speech_asr_result_audio_processed.argtypes = [ctypes.c_void_p]
        dll.nemo_speech_asr_result_audio_processed.restype = ctypes.c_float
        dll.nemo_speech_asr_result_transcript.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        dll.nemo_speech_asr_result_transcript.restype = ctypes.c_char_p
        dll.nemo_speech_asr_result_destroy.argtypes = [ctypes.c_void_p]
        dll.nemo_speech_asr_result_destroy.restype = None
        dll.nemo_speech_asr_last_error.argtypes = []
        dll.nemo_speech_asr_last_error.restype = ctypes.c_char_p

    def _check(self, status: int) -> None:
        if status == 0:
            return
        raw = self._dll.nemo_speech_asr_last_error()
        detail = raw.decode("utf-8", errors="replace") if raw else ""
        raise AsrRuntimeError(detail or f"NeMo-Speech ASR error {status}")

    def create_recognizer(
        self, model_path: Path, options: NeMoRuntimeOptions | None = None
    ) -> ctypes.c_void_p:
        runtime_options = options or NeMoRuntimeOptions()
        encoded_path = str(model_path.resolve()).encode("utf-8")
        backend = _BackendConfig(ctypes.sizeof(_BackendConfig), -1)
        model = _ModelConfig(ctypes.sizeof(_ModelConfig), encoded_path, None)
        streaming = _StreamingConfig(
            ctypes.sizeof(_StreamingConfig),
            STREAM_CHUNK_SECONDS,
            0.0,
            0.0,
            runtime_options.rnnt_right_context,
        )
        endpointing = _EndpointingConfig(
            ctypes.sizeof(_EndpointingConfig), True, False, runtime_options.endpoint_silence_ms
        )
        config = _RecognizerConfig(
            ctypes.sizeof(_RecognizerConfig),
            ctypes.pointer(backend),
            ctypes.pointer(model),
            ctypes.pointer(streaming),
            None,
            None,
            ctypes.pointer(endpointing),
            None,
            None,
            None,
        )
        handle = ctypes.c_void_p()
        self._check(self._dll.nemo_speech_asr_create(ctypes.byref(config), ctypes.byref(handle)))
        if not handle.value:
            raise AsrRuntimeError("NeMo-Speech no creó el reconocedor")
        return handle

    @property
    def supports_offline_recognition(self) -> bool:
        return self._recognize_f32 is not None

    def recognize_f32(
        self,
        recognizer: ctypes.c_void_p,
        samples: np.ndarray,
        language_code: str,
        sample_rate: int,
    ) -> str:
        if self._recognize_f32 is None:
            raise AsrRuntimeError("El C ABI local no expone reconocimiento offline")
        if not samples.size:
            return ""
        if sample_rate < 8000 or sample_rate > 96000:
            raise ValueError("La frecuencia de audio debe estar entre 8 y 96 kHz")
        contiguous = np.ascontiguousarray(samples, dtype=np.float32)
        pointer = contiguous.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        options = self._dll.nemo_speech_asr_recognition_options_default()
        options.language_code = language_code.encode("ascii")
        options.interim_results = False
        options.enable_automatic_punctuation = True
        result_handle = ctypes.c_void_p()
        self._check(
            self._recognize_f32(
                recognizer,
                ctypes.byref(options),
                pointer,
                contiguous.size,
                sample_rate,
                ctypes.byref(result_handle),
            )
        )
        if not result_handle.value:
            return ""
        try:
            raw_text = self._dll.nemo_speech_asr_result_transcript(result_handle, 0)
            return raw_text.decode("utf-8", errors="replace").strip() if raw_text else ""
        finally:
            self._dll.nemo_speech_asr_result_destroy(result_handle)

    def open_stream(self, recognizer: ctypes.c_void_p, language_code: str) -> ctypes.c_void_p:
        options = self._dll.nemo_speech_asr_recognition_options_default()
        options.language_code = language_code.encode("ascii")
        options.interim_results = True
        options.enable_automatic_punctuation = True
        handle = ctypes.c_void_p()
        self._check(
            self._dll.nemo_speech_asr_streaming_recognize(
                recognizer, ctypes.byref(options), ctypes.byref(handle)
            )
        )
        if not handle.value:
            raise AsrRuntimeError("NeMo-Speech no creó el stream de reconocimiento")
        return handle

    def push_and_drain(self, stream: ctypes.c_void_p, samples: np.ndarray, sample_rate: int) -> list[_NativeResult]:
        contiguous = np.ascontiguousarray(samples, dtype=np.float32)
        pointer = contiguous.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        self._check(
            self._dll.nemo_speech_asr_stream_push_f32(
                stream, pointer, contiguous.size, sample_rate
            )
        )
        output: list[_NativeResult] = []
        while True:
            result_handle = ctypes.c_void_p()
            self._check(
                self._dll.nemo_speech_asr_stream_next(stream, ctypes.byref(result_handle))
            )
            if not result_handle.value:
                break
            try:
                raw_text = self._dll.nemo_speech_asr_result_transcript(result_handle, 0)
                text = raw_text.decode("utf-8", errors="replace").strip() if raw_text else ""
                output.append(
                    _NativeResult(
                        text,
                        bool(self._dll.nemo_speech_asr_result_is_final(result_handle)),
                        float(self._dll.nemo_speech_asr_result_audio_processed(result_handle)),
                    )
                )
            finally:
                self._dll.nemo_speech_asr_result_destroy(result_handle)
        return output

    def close_stream(self, stream: ctypes.c_void_p) -> None:
        self._dll.nemo_speech_asr_stream_close(stream)

    def destroy_recognizer(self, recognizer: ctypes.c_void_p) -> None:
        self._dll.nemo_speech_asr_destroy(recognizer)


class NeMoStreamingRecognizer:
    """In-process NeMo-Speech.cpp ASR, explicitly configured for CPU."""

    def __init__(
        self,
        runtime_home: Path,
        model_path: Path,
        api: _CAbi | None = None,
        options: NeMoRuntimeOptions | None = None,
    ) -> None:
        dll_path = runtime_home / "bin" / "nemo_speech_asr_c.dll"
        if not dll_path.is_file():
            raise AsrRuntimeError("Falta nemo_speech_asr_c.dll")
        if not model_path.is_file():
            raise AsrRuntimeError("Falta el modelo local de ASR NeMo")
        self._api = api or _CAbi(dll_path)
        self.options = options or NeMoRuntimeOptions()
        self._handle = self._api.create_recognizer(model_path, self.options)
        self._closed = False

    def open_stream(self, language_code: str) -> NeMoStreamingStream:
        if self._closed:
            raise AsrRuntimeError("El reconocedor ya está cerrado")
        if language_code not in {"en-US", "en-GB", "es-ES", "es-US"}:
            raise ValueError("El modelo ASR no declara el idioma seleccionado")
        return NeMoStreamingStream(self._api, self._api.open_stream(self._handle, language_code))

    @property
    def supports_offline_recognition(self) -> bool:
        return bool(getattr(self._api, "supports_offline_recognition", True))

    def recognize_f32(
        self,
        samples: np.ndarray,
        language_code: str,
        sample_rate: int = STREAM_SAMPLE_RATE,
    ) -> str:
        if self._closed:
            raise AsrRuntimeError("El reconocedor ya está cerrado")
        if language_code not in {"en-US", "en-GB", "es-ES", "es-US"}:
            raise ValueError("El modelo ASR no declara el idioma seleccionado")
        if sample_rate < 8000 or sample_rate > 96000:
            raise ValueError("La frecuencia de audio debe estar entre 8 y 96 kHz")
        if samples.size == 0:
            return ""
        return self._api.recognize_f32(self._handle, samples, language_code, sample_rate)

    def close(self) -> None:
        if not self._closed:
            self._api.destroy_recognizer(self._handle)
            self._closed = True


class NeMoStreamingStream:
    def __init__(self, api: _CAbi, handle: ctypes.c_void_p) -> None:
        self._api = api
        self._handle = handle
        self._closed = False

    def push(self, samples: np.ndarray, sample_rate: int = STREAM_SAMPLE_RATE) -> list[_NativeResult]:
        if self._closed:
            raise AsrRuntimeError("El stream ya está cerrado")
        if sample_rate < 8000 or sample_rate > 96000:
            raise ValueError("La frecuencia de audio debe estar entre 8 y 96 kHz")
        if samples.size == 0:
            return []
        return self._api.push_and_drain(self._handle, samples, sample_rate)

    def close(self) -> None:
        if not self._closed:
            self._api.close_stream(self._handle)
            self._closed = True
