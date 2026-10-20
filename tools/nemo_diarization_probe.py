"""Probe NeMo Sortformer streaming diarization with synthetic audio in memory."""

from __future__ import annotations

import argparse
import base64
import ctypes
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import wave

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ASR_DLL = PROJECT_ROOT / ".toolcache" / "NeMoSpeech" / "bin" / "nemo_speech_asr_c.dll"
DEFAULT_MODEL = (
    Path(os.environ.get("LOCALAPPDATA", ""))
    / "NeMoSpeech"
    / "models"
    / "nvidia"
    / "Nemotron-3-Diarization"
    / "f667ed73aee57d40cc39428eb768b4fd87a0a29e"
    / "Nemotron-3-Diarization.q8_0.gguf"
)
SAMPLE_RATE = 16000
CHUNK_SAMPLES = int(SAMPLE_RATE * 0.16)


class _ModelConfig(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("model_path", ctypes.c_char_p),
        ("gpu", ctypes.c_int32),
        ("preset", ctypes.c_char_p),
        ("chunk_frames", ctypes.c_int32),
        ("right_context_frames", ctypes.c_int32),
        ("left_context_frames", ctypes.c_int32),
        ("fifo_frames", ctypes.c_int32),
        ("spkcache_frames", ctypes.c_int32),
        ("update_period_frames", ctypes.c_int32),
    ]


class _Segment(ctypes.Structure):
    _fields_ = [
        ("start_time", ctypes.c_double),
        ("end_time", ctypes.c_double),
        ("speaker", ctypes.c_int32),
    ]


def synthesize_turns() -> list[bytes]:
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if powershell is None:
        raise RuntimeError("No se encontró Windows PowerShell para sintetizar voces")
    turns = [
        ("Microsoft Zira Desktop", "Good morning. I will explain the deployment plan."),
        ("Microsoft David Desktop", "Please send me the meeting notes after lunch."),
        ("Microsoft Zira Desktop", "The service starts at nine o'clock."),
        ("Microsoft David Desktop", "I will review the schedule today."),
    ]
    payload = base64.b64encode(json.dumps(turns).encode("utf-8")).decode("ascii")
    script = rf"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$turns = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')) | ConvertFrom-Json
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
foreach ($turn in $turns) {{
  $voice = $synth.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Name -eq $turn[0] }} | Select-Object -First 1
  if ($null -eq $voice) {{ throw ('No está instalada la voz ' + $turn[0]) }}
  $synth.SelectVoice($voice.VoiceInfo.Name)
  $memory = New-Object System.IO.MemoryStream
  $synth.SetOutputToWaveStream($memory)
  $synth.Speak($turn[1])
  $synth.SetOutputToNull()
  [Console]::WriteLine([Convert]::ToBase64String($memory.ToArray()))
  $memory.Dispose()
}}
$synth.Dispose()
"""
    result = subprocess.run(
        [powershell, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return [base64.b64decode(line.strip()) for line in result.stdout.splitlines() if line.strip()]


def pcm_from_wavs(wavs: list[bytes]) -> tuple[np.ndarray, list[tuple[float, float, int]]]:
    pieces: list[np.ndarray] = []
    reference_turns: list[tuple[float, float, int]] = []
    source_rate: int | None = None
    channels: int | None = None
    cursor_seconds = 0.0
    for index, data in enumerate(wavs):
        with wave.open(io.BytesIO(data), "rb") as reader:
            if reader.getsampwidth() != 2:
                raise RuntimeError("System.Speech no generó PCM16")
            rate, current_channels = reader.getframerate(), reader.getnchannels()
            if source_rate is None:
                source_rate, channels = rate, current_channels
            if (rate, current_channels) != (source_rate, channels):
                raise RuntimeError("Las voces sintéticas tienen formatos distintos")
            samples = np.frombuffer(reader.readframes(reader.getnframes()), dtype=np.int16)
        if current_channels != 1:
            samples = samples.reshape(-1, current_channels).mean(axis=1).astype(np.int16)
        if index:
            silence_samples = int(rate * 0.6)
            pieces.append(np.zeros(silence_samples, dtype=np.int16))
            cursor_seconds += silence_samples / rate
        turn_duration = samples.size / rate
        reference_turns.append((cursor_seconds, cursor_seconds + turn_duration, 1 if index % 2 == 0 else 2))
        cursor_seconds += turn_duration
        pieces.append(samples)
    joined = np.concatenate(pieces).astype(np.float32) / 32768.0
    if source_rate != SAMPLE_RATE:
        import soxr

        joined = soxr.resample(joined, source_rate, SAMPLE_RATE, quality="MQ")
    return np.ascontiguousarray(joined, dtype=np.float32), reference_turns


def _read_segments(runtime: ctypes.CDLL, stream: ctypes.c_void_p) -> list[_Segment]:
    count = ctypes.c_size_t()
    status = runtime.nemo_speech_diar_segments(stream, None, None, 0, ctypes.byref(count))
    if status:
        error = runtime.nemo_speech_asr_last_error()
        raise RuntimeError(error.decode("utf-8", errors="replace") if error else f"status={status}")
    segments = (_Segment * count.value)()
    if count.value:
        status = runtime.nemo_speech_diar_segments(
            stream, None, segments, count.value, ctypes.byref(count)
        )
        if status:
            error = runtime.nemo_speech_asr_last_error()
            raise RuntimeError(error.decode("utf-8", errors="replace") if error else f"status={status}")
    return list(segments)


def probe(model_path: Path, paced: bool = False) -> None:
    if not ASR_DLL.is_file():
        raise FileNotFoundError(f"Falta el runtime local: {ASR_DLL}")
    if not model_path.is_file():
        raise FileNotFoundError(f"Falta el modelo diarization: {model_path}")

    dll_directory = os.add_dll_directory(str(ASR_DLL.parent))
    runtime = ctypes.CDLL(str(ASR_DLL))
    runtime.nemo_speech_diar_create.argtypes = [ctypes.POINTER(_ModelConfig), ctypes.POINTER(ctypes.c_void_p)]
    runtime.nemo_speech_diar_create.restype = ctypes.c_int
    runtime.nemo_speech_diar_destroy.argtypes = [ctypes.c_void_p]
    runtime.nemo_speech_diar_destroy.restype = None
    runtime.nemo_speech_diar_stream_open.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    runtime.nemo_speech_diar_stream_open.restype = ctypes.c_int
    runtime.nemo_speech_diar_stream_push_f32.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_float),
        ctypes.c_size_t,
        ctypes.c_int32,
    ]
    runtime.nemo_speech_diar_stream_push_f32.restype = ctypes.c_int
    runtime.nemo_speech_diar_stream_finish.argtypes = [ctypes.c_void_p]
    runtime.nemo_speech_diar_stream_finish.restype = ctypes.c_int
    runtime.nemo_speech_diar_stream_close.argtypes = [ctypes.c_void_p]
    runtime.nemo_speech_diar_stream_close.restype = None
    runtime.nemo_speech_diar_segments.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_Segment),
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    runtime.nemo_speech_diar_segments.restype = ctypes.c_int
    runtime.nemo_speech_asr_last_error.argtypes = []
    runtime.nemo_speech_asr_last_error.restype = ctypes.c_char_p

    def check(status: int) -> None:
        if status:
            error = runtime.nemo_speech_asr_last_error()
            raise RuntimeError(error.decode("utf-8", errors="replace") if error else f"status={status}")

    preset = b"v3-streaming"
    config = _ModelConfig(
        ctypes.sizeof(_ModelConfig), str(model_path.resolve()).encode("utf-8"), -1, preset, 0, 0, -1, 0, 0, 0
    )
    model = ctypes.c_void_p()
    check(runtime.nemo_speech_diar_create(ctypes.byref(config), ctypes.byref(model)))
    stream = ctypes.c_void_p()
    try:
        check(runtime.nemo_speech_diar_stream_open(model, ctypes.byref(stream)))
        audio, reference_turns = pcm_from_wavs(synthesize_turns())
        started = time.perf_counter()
        chunk_times: list[float] = []
        ingress_times: list[tuple[float, float]] = []
        first_segment_delays: dict[tuple[int, int], float] = {}
        segments: list[_Segment] = []
        processing_seconds = 0.0
        for start in range(0, audio.size, CHUNK_SAMPLES):
            chunk = audio[start : start + CHUNK_SAMPLES]
            if chunk.size < CHUNK_SAMPLES:
                chunk = np.pad(chunk, (0, CHUNK_SAMPLES - chunk.size))
            chunk = np.ascontiguousarray(chunk, dtype=np.float32)
            pointer = chunk.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
            if paced:
                scheduled_ingress = started + start / SAMPLE_RATE
                remaining = scheduled_ingress - time.perf_counter()
                if remaining > 0:
                    time.sleep(remaining)
            ingress_at = time.perf_counter()
            audio_end = min(start + CHUNK_SAMPLES, audio.size) / SAMPLE_RATE
            ingress_times.append((audio_end, ingress_at))
            before = time.perf_counter()
            check(runtime.nemo_speech_diar_stream_push_f32(stream, pointer, chunk.size, SAMPLE_RATE))
            chunk_finished = time.perf_counter()
            chunk_times.append((chunk_finished - before) * 1000)
            processing_seconds += chunk_finished - before
            segments = _read_segments(runtime, stream)
            for segment in segments:
                key = (int(segment.speaker), round(float(segment.start_time) * 10))
                if key in first_segment_delays:
                    continue
                arrival = next(
                    (time_value for end_time, time_value in ingress_times if end_time >= segment.end_time),
                    ingress_at,
                )
                first_segment_delays[key] = max(0.0, (time.perf_counter() - arrival) * 1000)
        check(runtime.nemo_speech_diar_stream_finish(stream))
        segments = _read_segments(runtime, stream)
        elapsed = time.perf_counter() - started
        speaker_ids = sorted({int(segment.speaker) for segment in segments})
        sorted_times = sorted(chunk_times)
        p95 = sorted_times[min(len(sorted_times) - 1, int(len(sorted_times) * 0.95))]
        duration = audio.size / SAMPLE_RATE
        print("Modelo: Nemotron-Diarization Q8_0 · dispositivo CPU · preset v3-streaming")
        print(
            f"Audio sintético en memoria: {duration:.2f}s · proceso: {processing_seconds:.2f}s · "
            f"tiempo transcurrido: {elapsed:.2f}s · RTF de proceso: {processing_seconds / duration:.2f}x"
        )
        if paced:
            print("Entrada: bloques de 160 ms acompasados a tiempo de audio")
        else:
            print("Entrada: bloques enviados tan rápido como permite el proceso (sin acompasar)")
        print(f"Push 160ms: mediana {np.median(chunk_times):.1f}ms · p95 {p95:.1f}ms")
        print(f"Etiquetas detectadas: {speaker_ids or 'ninguna'} · segmentos: {len(segments)}")
        if first_segment_delays:
            delays = sorted(first_segment_delays.values())
            delay_p95 = delays[min(len(delays) - 1, int(len(delays) * 0.95))]
            print(
                f"Primera aparición de segmento tras la entrada de su bloque: "
                f"mediana {np.median(delays):.1f}ms · p95 {delay_p95:.1f}ms · n={len(delays)}"
            )
        else:
            print("Primera aparición de segmento tras entrada: no medible; no se emitieron segmentos")
        turn_labels: list[int | None] = []
        for start_time, end_time, expected_voice in reference_turns:
            overlap_by_speaker: dict[int, float] = {}
            for segment in segments:
                overlap = max(
                    0.0,
                    min(end_time, float(segment.end_time)) - max(start_time, float(segment.start_time)),
                )
                if overlap:
                    speaker = int(segment.speaker)
                    overlap_by_speaker[speaker] = overlap_by_speaker.get(speaker, 0.0) + overlap
            detected = max(overlap_by_speaker, key=overlap_by_speaker.get) if overlap_by_speaker else None
            turn_labels.append(detected)
            expected = "A" if expected_voice == 1 else "B"
            detected_text = f"Participante {detected}" if detected is not None else "sin clasificar"
            print(
                f"  Turno sintético voz {expected} {start_time:.2f}–{end_time:.2f}s: "
                f"{detected_text}"
            )
        expected_voices = [1 if index % 2 == 0 else 2 for index in range(len(turn_labels))]
        voice_mapping: dict[int, int] = {}
        mapping_conflicts = 0
        for expected, detected in zip(expected_voices, turn_labels, strict=True):
            if detected is None:
                mapping_conflicts += 1
            elif expected in voice_mapping and voice_mapping[expected] != detected:
                mapping_conflicts += 1
            else:
                voice_mapping[expected] = detected
        distinct_ids = len(set(voice_mapping.values()))
        if distinct_ids < len(set(expected_voices)):
            mapping_conflicts += 1
        stable_count = sum(
            1 for expected, detected in zip(expected_voices, turn_labels, strict=True)
            if detected is not None and voice_mapping.get(expected) == detected
        )
        print(
            f"Reutilización consistente de ID en voz sintética: {stable_count}/{len(turn_labels)} turnos; "
            f"IDs distintos por voz={distinct_ids}/{len(set(expected_voices))}; conflictos={mapping_conflicts}"
        )
        for segment in segments:
            print(f"  Segmento {segment.start_time:.2f}–{segment.end_time:.2f}s: Participante {segment.speaker}")
    finally:
        if stream.value:
            runtime.nemo_speech_diar_stream_close(stream)
        runtime.nemo_speech_diar_destroy(model)
        dll_directory.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prueba CPU de diarización NeMo streaming con voces sintéticas en memoria; no guarda audio."
    )
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument(
        "--paced",
        action="store_true",
        help="Acompasa los bloques a 160 ms de audio para medir aparición de segmentos en un flujo simulado en tiempo real.",
    )
    args = parser.parse_args()
    probe(args.model, paced=args.paced)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
