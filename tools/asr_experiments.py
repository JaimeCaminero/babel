from __future__ import annotations

import argparse
import base64
import ctypes
from dataclasses import dataclass
import io
import json
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
import soxr

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from babel.adapters.asr.nemo_speech_cpp import (  # noqa: E402
    STREAM_CHUNK_SECONDS,
    STREAM_SAMPLE_RATE,
    NeMoRuntimeOptions,
    NeMoStreamingRecognizer,
    find_model_path,
    resolve_runtime_home,
)
from babel.adapters.audio.windows.wasapi_microphone import AudioBlock  # noqa: E402
from babel.adapters.translation.ctranslate2_marian import CTranslate2MarianTranslator  # noqa: E402
from babel.application.asr_experiments import SignalDiagnostics, word_error_rate  # noqa: E402
from babel.application.live_microphone import (  # noqa: E402
    ASR_CHUNK_SAMPLES,
    MIN_VOICE_RMS,
    PRE_ROLL_CHUNKS,
    LiveMicrophoneSession,
)
from babel.application.local_models import warm_up  # noqa: E402
from babel.adapters.audio.windows.wasapi_microphone import InputDevice  # noqa: E402
from babel.domain.types import TranslationDirection  # noqa: E402
from babel.adapters.windows_performance import (  # noqa: E402
    configure_inference_threads,
    disable_power_throttling,
)


@dataclass(frozen=True, slots=True)
class _SyntheticPhrase:
    key: str
    tts_language: str
    asr_language: str
    direction: TranslationDirection
    reference: str


PHRASES = (
    _SyntheticPhrase(
        "en",
        "en",
        "en-US",
        TranslationDirection.ENGLISH_TO_SPANISH,
        "Good morning. Can we review the deployment plan and the date of the meeting?",
    ),
    _SyntheticPhrase(
        "es",
        "es",
        "es-ES",
        TranslationDirection.SPANISH_TO_ENGLISH,
        "Buenos días. ¿Podemos revisar el plan de despliegue y la fecha de la reunión?",
    ),
)


def synthesize_in_memory(language: str, text: str) -> bytes:
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if powershell is None:
        raise RuntimeError("No se encontró Windows PowerShell para sintetizar voz en memoria")
    payload = base64.b64encode(
        json.dumps({"language": language, "text": text}, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")
    script = rf"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$payload = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')) | ConvertFrom-Json
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice = $synth.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Culture.Name -like ($payload.language + '*') }} | Select-Object -First 1
if ($null -eq $voice) {{ throw ('No hay voz instalada para ' + $payload.language) }}
$synth.SelectVoice($voice.VoiceInfo.Name)
$memory = New-Object System.IO.MemoryStream
$synth.SetOutputToWaveStream($memory)
$synth.Speak($payload.text)
$synth.SetOutputToNull()
$bytes = $memory.ToArray()
$memory.Dispose()
$synth.Dispose()
[Console]::Write([Convert]::ToBase64String($bytes))
"""
    try:
        result = subprocess.run(
            [powershell, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
            check=True,
            capture_output=True,
            text=True,
            timeout=45,
        )
    except subprocess.CalledProcessError:
        raise RuntimeError("Windows TTS sintética falló; la salida se omitió") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Windows TTS sintética excedió el límite; la salida se omitió") from None
    return base64.b64decode(result.stdout.strip())


def decode_wave(wave_bytes: bytes) -> tuple[np.ndarray, int, bytes, int]:
    with wave.open(io.BytesIO(wave_bytes), "rb") as wav:
        channels = wav.getnchannels()
        rate = wav.getframerate()
        width = wav.getsampwidth()
        pcm = wav.readframes(wav.getnframes())
    if width != 2 or channels < 1:
        raise RuntimeError("La síntesis no produjo PCM16 válido")
    block = AudioBlock(0.0, rate, channels, pcm)
    mono = LiveMicrophoneSession._to_mono_float(block)
    resampled = soxr.resample(mono, rate, STREAM_SAMPLE_RATE, quality="MQ")
    return np.ascontiguousarray(resampled, dtype=np.float32), rate, pcm, channels


def diagnose_synthetic_signal(
    phrase: _SyntheticPhrase,
    samples: np.ndarray,
    original_pcm: bytes,
    channels: int,
    original_rate: int,
) -> SignalDiagnostics:
    diagnostic = SignalDiagnostics()
    source = f"synthetic_tts_{phrase.key}"
    diagnostic.record_block(source, original_pcm, channels=channels)
    original_mono = LiveMicrophoneSession._to_mono_float(
        AudioBlock(0.0, original_rate, channels, original_pcm)
    )
    diagnostic.record_downmix(source, original_mono)
    pre_roll: list[np.ndarray] = []
    active = False
    for offset in range(0, samples.size - ASR_CHUNK_SAMPLES + 1, ASR_CHUNK_SAMPLES):
        chunk = samples[offset : offset + ASR_CHUNK_SAMPLES]
        rms = float(np.sqrt(np.mean(chunk * chunk)))
        above_gate = rms >= MIN_VOICE_RMS
        skipped = not above_gate and not active
        diagnostic.record_gate_chunk(
            source,
            below_gate=not above_gate,
            skipped_by_gate=skipped,
        )
        if above_gate and not active:
            diagnostic.record_pre_roll(
                source,
                chunks=len(pre_roll),
                samples=sum(int(item.size) for item in pre_roll),
            )
            active = True
        elif not above_gate and not active:
            pre_roll.append(chunk)
            if len(pre_roll) > PRE_ROLL_CHUNKS:
                del pre_roll[0]
    return diagnostic


def process_working_set_bytes() -> int | None:
    if sys.platform != "win32":
        return None

    class _MemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_ulong),
            ("PageFaultCount", ctypes.c_ulong),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = _MemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.windll.psapi
    psapi.GetProcessMemoryInfo.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_MemoryCounters),
        ctypes.c_ulong,
    ]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    process = kernel32.GetCurrentProcess()
    if not psapi.GetProcessMemoryInfo(
        process, ctypes.byref(counters), counters.cb
    ):
        return None
    return int(counters.WorkingSetSize)


def _run_streaming(
    recognizer: NeMoStreamingRecognizer,
    phrase: _SyntheticPhrase,
    samples: np.ndarray,
    translator: CTranslate2MarianTranslator,
    *,
    second_pass: bool = False,
) -> dict[str, object]:
    silence = np.zeros(int(STREAM_SAMPLE_RATE * 1.6), dtype=np.float32)
    input_samples = np.concatenate((samples, silence))
    stream = recognizer.open_stream(phrase.asr_language)
    started = time.monotonic()
    chunk_size = int(STREAM_SAMPLE_RATE * STREAM_CHUNK_SECONDS)
    first_provisional_ms: float | None = None
    streaming_final = ""
    final_capture_ms: float | None = None
    final_end_sample = input_samples.size
    try:
        for offset in range(0, input_samples.size, chunk_size):
            scheduled = started + offset / STREAM_SAMPLE_RATE
            remaining = scheduled - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            chunk = input_samples[offset : offset + chunk_size]
            results = stream.push(chunk, STREAM_SAMPLE_RATE)
            completed = time.monotonic()
            for result in results:
                text = result.text.strip()
                if not text:
                    continue
                if result.is_final:
                    streaming_final = text
                    final_capture_ms = (completed - started) * 1000.0
                    final_end_sample = min(input_samples.size, offset + chunk.size)
                    break
                if first_provisional_ms is None:
                    first_provisional_ms = (completed - started) * 1000.0
            if streaming_final:
                break
    finally:
        stream.close()

    result_text = streaming_final
    second_pass_ms: float | None = None
    second_pass_used = False
    if second_pass and streaming_final and final_capture_ms is not None:
        second_started = time.monotonic()
        try:
            candidate = recognizer.recognize_f32(
                input_samples[:final_end_sample],
                phrase.asr_language,
                STREAM_SAMPLE_RATE,
            ).strip()
            second_pass_ms = (time.monotonic() - second_started) * 1000.0
            if candidate:
                result_text = candidate
                second_pass_used = True
        except Exception:
            second_pass_ms = (time.monotonic() - second_started) * 1000.0

    translation_started = time.monotonic()
    if result_text:
        translator.translate(result_text, phrase.direction)
    translation_finished = time.monotonic()
    elapsed_until_translation_ms = (translation_finished - started) * 1000.0
    streaming_wer = (
        word_error_rate(phrase.reference, streaming_final) if streaming_final else None
    )
    selected_wer = word_error_rate(phrase.reference, result_text) if result_text else None
    return {
        "language": phrase.key,
        "direction": phrase.direction.value,
        "audio_kind": "synthetic_windows_tts",
        "input_duration_ms": samples.size / STREAM_SAMPLE_RATE * 1000.0,
        "playback_to_first_provisional_model_only_ms": first_provisional_ms,
        "playback_to_streaming_final_model_only_ms": final_capture_ms,
        "streaming_final_wer_vs_synthetic_reference": streaming_wer,
        "selected_final_wer_vs_synthetic_reference": selected_wer,
        "selected_wer_delta_vs_streaming": (
            selected_wer - streaming_wer
            if selected_wer is not None and streaming_wer is not None
            else None
        ),
        "translation_evaluable": False,
        "translation_compute_ms": (translation_finished - translation_started) * 1000.0,
        "playback_to_translation_model_only_ms": elapsed_until_translation_ms if result_text else None,
        "audio_queue_drops_evaluated": False,
        "second_pass_used": second_pass_used,
        "second_pass_ms": second_pass_ms,
    }


def _load_local_models(models_dir: Path):
    runtime_home = resolve_runtime_home(models_dir)
    model_path = find_model_path(models_dir)
    if runtime_home is None or model_path is None:
        raise FileNotFoundError("Falta el runtime o el GGUF local de Nemotron")
    translator = CTranslate2MarianTranslator(models_dir / "mt")
    return runtime_home, model_path, translator


def run_matrix(models_dir: Path) -> dict[str, object]:
    runtime_home, model_path, translator = _load_local_models(models_dir)
    clips: dict[str, tuple[_SyntheticPhrase, np.ndarray, SignalDiagnostics]] = {}
    for phrase in PHRASES:
        pcm = synthesize_in_memory(phrase.tts_language, phrase.reference)
        samples, original_rate, original_pcm, channels = decode_wave(pcm)
        clips[phrase.key] = (
            phrase,
            samples,
            diagnose_synthetic_signal(
                phrase,
                samples,
                original_pcm,
                channels,
                original_rate,
            ),
        )
        del pcm, original_pcm

    configure_inference_threads()
    disable_power_throttling()
    rows: list[dict[str, object]] = []
    for options in NeMoRuntimeOptions.experiment_matrix():
        load_started = time.monotonic()
        recognizer = NeMoStreamingRecognizer(runtime_home, model_path, options=options)
        load_ms = (time.monotonic() - load_started) * 1000.0
        try:
            warm_started = time.monotonic()
            warm_up(recognizer, translator, None)
            warmup_ms = (time.monotonic() - warm_started) * 1000.0
            for phrase, samples, _diagnostics in clips.values():
                row = _run_streaming(recognizer, phrase, samples, translator)
                row["rnnt_right_context"] = options.rnnt_right_context
                row["endpoint_silence_ms"] = options.endpoint_silence_ms
                row["recognizer_load_ms"] = load_ms
                row["warmup_ms"] = warmup_ms
                row["working_set_bytes"] = process_working_set_bytes()
                rows.append(row)
        finally:
            recognizer.close()

    signal_summary: dict[str, object] = {}
    for _phrase, _samples, diagnostic in clips.values():
        signal_summary.update(diagnostic.snapshot()["sources"])
    return {
        "experiment": "T-84_nemo_streaming_matrix",
        "audio_kind": "synthetic_windows_tts",
        "execution_scope": "sequential paced playback into NeMo streaming; ASR/translation model timing excludes Babel capture, queue, live gate, and UI",
        "audio_queue_scope": "not evaluated by this harness",
        "quality_scope": "WER is against the generated phrase only; synthetic audio is not representative of Teams speech",
        "translation_quality_evaluable": False,
        "baseline": {"rnnt_right_context": 1, "endpoint_silence_ms": 300},
        "signal_diagnostics": signal_summary,
        "rows": rows,
    }


def run_second_pass(models_dir: Path) -> dict[str, object]:
    runtime_home, model_path, translator = _load_local_models(models_dir)
    clips: list[tuple[_SyntheticPhrase, np.ndarray]] = []
    for phrase in PHRASES:
        pcm = synthesize_in_memory(phrase.tts_language, phrase.reference)
        samples, _rate, _original_pcm, _channels = decode_wave(pcm)
        clips.append((phrase, samples))
        del pcm, _original_pcm

    configure_inference_threads()
    disable_power_throttling()
    load_started = time.monotonic()
    recognizer = NeMoStreamingRecognizer(runtime_home, model_path)
    load_ms = (time.monotonic() - load_started) * 1000.0
    try:
        warm_started = time.monotonic()
        warm_up(recognizer, translator, None)
        warmup_ms = (time.monotonic() - warm_started) * 1000.0
        rows = [_run_streaming(recognizer, phrase, samples, translator, second_pass=True)
                for phrase, samples in clips]
    finally:
        recognizer.close()
    for row in rows:
        row["recognizer_load_ms"] = load_ms
        row["warmup_ms"] = warmup_ms
        row["working_set_bytes"] = process_working_set_bytes()
    return {
        "experiment": "T-85_optional_full_utterance_second_pass",
        "audio_kind": "synthetic_windows_tts",
        "execution_scope": "sequential paced playback into NeMo streaming; ASR/translation model timing excludes Babel capture, queue, live gate, and UI",
        "audio_queue_scope": "not evaluated by this harness",
        "quality_scope": "WER is against the generated phrase only; synthetic audio is not representative of Teams speech",
        "translation_quality_evaluable": False,
        "defaults_preserved": {"rnnt_right_context": 1, "endpoint_silence_ms": 300},
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Experimentos ASR opt-in con TTS sintética en memoria; no guarda audio ni texto."
    )
    parser.add_argument("command", choices=("matrix", "second-pass"))
    parser.add_argument("--models-dir", type=Path, default=PROJECT_ROOT / ".models")
    parser.add_argument("--opt-in", action="store_true", help="Confirma ejecutar la comparación local")
    args = parser.parse_args()
    if not args.opt_in:
        parser.error("añade --opt-in para ejecutar el experimento")
    result = run_matrix(args.models_dir) if args.command == "matrix" else run_second_pass(args.models_dir)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
