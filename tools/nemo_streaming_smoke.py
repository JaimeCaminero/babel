from __future__ import annotations

import argparse
import base64
import io
import json
from pathlib import Path
import queue
import shutil
import subprocess
import sys
from threading import Thread
import time
import wave

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from babel.adapters.asr.nemo_speech_cpp import (  # noqa: E402
    STREAM_SAMPLE_RATE,
    NeMoStreamingRecognizer,
    find_model_path,
    resolve_runtime_home,
)
from babel.adapters.audio.windows.wasapi_microphone import AudioBlock, InputDevice  # noqa: E402
from babel.adapters.speakers.sherpa_onnx_clusterer import SherpaSpeakerLabeler  # noqa: E402
from babel.adapters.translation.ctranslate2_marian import CTranslate2MarianTranslator  # noqa: E402
from babel.adapters.windows_performance import (  # noqa: E402
    configure_inference_threads,
    disable_power_throttling,
)
from babel.application.live_microphone import LiveMicrophoneSession  # noqa: E402
from babel.domain.types import AudioSource, TranslationDirection  # noqa: E402


PHRASES = (
    (
        "en",
        "en-US",
        TranslationDirection.ENGLISH_TO_SPANISH,
        "Good morning. Can we review the deployment plan and the date of the meeting?",
    ),
    (
        "es",
        "es-ES",
        TranslationDirection.SPANISH_TO_ENGLISH,
        "Buenos días. ¿Podemos revisar el plan de despliegue y la fecha de la reunión?",
    ),
)
SPEAKER_MODEL_FILENAME = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"


def synthesize_in_memory(language_prefix: str, text: str) -> bytes:
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if powershell is None:
        raise RuntimeError("No se encontró Windows PowerShell para crear voz sintética en memoria")
    payload = base64.b64encode(
        json.dumps({"language": language_prefix, "text": text}, ensure_ascii=False).encode("utf-8")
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
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Windows no pudo generar voz sintética en memoria") from exc
    return base64.b64decode(result.stdout.strip())


def queue_wave(session: LiveMicrophoneSession, wav_bytes: bytes, *, paced: bool = False) -> None:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
        rate = wav.getframerate()
        channels = wav.getnchannels()
        if wav.getsampwidth() != 2:
            raise RuntimeError("La voz sintética no se generó como PCM16")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    frame_count = int(rate * 0.16)
    padding = np.zeros(rate * 2 * channels, dtype=np.int16)
    samples = np.concatenate((samples, padding))
    values_per_chunk = frame_count * channels
    paced_start = time.monotonic()
    for offset in range(0, samples.size, values_per_chunk):
        if paced:
            scheduled = paced_start + (offset // values_per_chunk) * frame_count / rate
            remaining = scheduled - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
        pcm = samples[offset : offset + values_per_chunk]
        if pcm.size < frame_count * channels:
            pcm = np.pad(pcm, (0, frame_count * channels - pcm.size))
        block = AudioBlock(
            timestamp=time.time(),
            sample_rate=rate,
            channels=channels,
            pcm_s16le=pcm.tobytes(),
            is_silence=not bool(np.any(pcm)),
        )
        session._on_teams_audio_block(block)
        session._on_microphone_audio_block(block)


def run_smoke(*, paced: bool = False) -> None:
    models_dir = PROJECT_ROOT / ".models"
    runtime_home = resolve_runtime_home(models_dir)
    model_path = find_model_path(models_dir)
    if runtime_home is None or model_path is None:
        raise FileNotFoundError(
            "Falta el runtime/modelo NeMo. Ejecuta tools/install_nemo_speech.ps1 y babel.prepare_models."
        )
    speaker_model = models_dir / "speakers" / SPEAKER_MODEL_FILENAME
    if not speaker_model.is_file():
        raise FileNotFoundError("Falta el modelo local CAM++; ejecuta babel.prepare_models --speakers")

    configure_inference_threads()
    disable_power_throttling()
    recognizer = NeMoStreamingRecognizer(runtime_home, model_path)
    translator = CTranslate2MarianTranslator(models_dir / "mt")
    try:
        for language_prefix, locale, direction, phrase in PHRASES:
            session = LiveMicrophoneSession(
                device=InputDevice(0, "Smoke", 1, STREAM_SAMPLE_RATE),
                direction=direction,
                models_dir=models_dir,
                local_user_name="Prueba local",
            )
            speaker_labeler = SherpaSpeakerLabeler(speaker_model)
            voice = synthesize_in_memory(language_prefix, phrase)
            # Same topology as the app: one ASR thread serves both sources in turn.
            workers = [
                Thread(
                    target=session._run_pipeline,
                    args=(recognizer, translator, speaker_labeler),
                    daemon=True,
                )
            ]
            for worker in workers:
                worker.start()
            queue_wave(session, voice, paced=paced)

            messages = {source: [] for source in AudioSource}
            failure: str | None = None
            last_event_time = time.monotonic()
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    event = session.events.get(timeout=0.1)
                except queue.Empty:
                    if (
                        session._teams_audio_blocks.empty()
                        and session._microphone_audio_blocks.empty()
                        and time.monotonic() - last_event_time > 2.0
                    ):
                        break
                    continue
                last_event_time = time.monotonic()
                if event.kind in {"asr_error", "translation_error"}:
                    failure = event.kind
                    break
                if event.kind == "message" and event.message is not None:
                    messages[event.message.source].append(event.message)

            session._stop.set()
            for worker in workers:
                worker.join(timeout=3)
            if failure:
                raise RuntimeError(f"Falló el pipeline local durante {locale}: {failure}")
            if not any(messages.values()):
                raise RuntimeError(f"NeMo no confirmó ningún segmento en {locale}")
            missing_sources = [source.value for source, items in messages.items() if not items]
            if missing_sources:
                raise RuntimeError(f"NeMo no confirmó mensajes para: {', '.join(missing_sources)}")
            mode = "paced (160 ms)" if paced else "unpaced"
            print(f"{locale} -> {direction.value} [{mode}; Teams + mic]")
            for source, items in messages.items():
                for message in items:
                    print(
                        f"  {source.value}: {message.original_text} => "
                        f"{message.translated_text} [{message.author_label}]"
                    )
            del voice
    finally:
        recognizer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Smoke CPU efímero: sintetiza voz en memoria y comprueba ASR/MT EN↔ES sin guardar audio."
    )
    parser.add_argument(
        "--paced",
        action="store_true",
        help="Feed synthetic audio in 160 ms blocks to Teams and microphone streams concurrently.",
    )
    args = parser.parse_args()
    run_smoke(paced=args.paced)
