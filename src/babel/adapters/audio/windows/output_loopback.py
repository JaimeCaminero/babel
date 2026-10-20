"""WASAPI loopback of a whole output device: everything any application plays on it.

The user chose this route on 2026-10-20 because Teams Desktop yields silence with
process-loopback on the target laptop. It captures every application on the device,
not only Teams. PCM blocks are short-lived; nothing is written to disk.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event
import time

from babel.adapters.audio.windows.wasapi_microphone import PORTAUDIO_LOCK, AudioBlock

# WASAPI loopback delivers nothing while the device is idle. After this long without
# data, the gap is filled with silence so the recognizer can close the last sentence.
IDLE_SILENCE_AFTER_SECONDS = 0.2
POLL_SECONDS = 0.005


@dataclass(frozen=True, slots=True)
class OutputDevice:
    index: int
    name: str
    is_default: bool = False


def list_wasapi_outputs() -> list[OutputDevice]:
    try:
        import pyaudiowpatch as pyaudio
    except ImportError as exc:
        raise RuntimeError("Falta PyAudioWPatch. Instala las dependencias del proyecto.") from exc

    with PORTAUDIO_LOCK:
        return _list_outputs(pyaudio)


def _list_outputs(pyaudio) -> list[OutputDevice]:
    audio = pyaudio.PyAudio()
    try:
        wasapi = audio.get_host_api_info_by_type(pyaudio.paWASAPI)
        default_index = int(wasapi.get("defaultOutputDevice", -1))
        devices: list[OutputDevice] = []
        for index in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(index)
            if (
                int(info.get("hostApi", -1)) != int(wasapi["index"])
                or int(info.get("maxOutputChannels", 0)) < 1
                or info.get("isLoopbackDevice", False)
            ):
                continue
            devices.append(
                OutputDevice(index, str(info.get("name", "Salida WASAPI")), index == default_index)
            )
        return devices
    finally:
        audio.terminate()


class OutputLoopbackCapture:
    """Captures the selected output device; it does not filter by application."""

    def __init__(self, device: OutputDevice) -> None:
        self.device = device

    def run(
        self,
        stop_event: Event,
        on_started: Callable[[], None],
        on_audio_block: Callable[[AudioBlock], None],
        on_error: Callable[[str, int | None], None],
    ) -> None:
        try:
            import pyaudiowpatch as pyaudio
        except ImportError:
            on_error("open_output_loopback", None)
            return

        with PORTAUDIO_LOCK:
            audio = pyaudio.PyAudio()
        stream = None
        stage = "find_output_loopback"
        try:
            with PORTAUDIO_LOCK:
                info = audio.get_device_info_by_index(self.device.index)
                loopback = audio.get_wasapi_loopback_analogue_by_dict(info)
                channels = int(loopback["maxInputChannels"])
                rate = int(loopback["defaultSampleRate"])
                stage = "open_output_loopback"
                stream = audio.open(
                    format=pyaudio.paInt16,
                    channels=channels,
                    rate=rate,
                    input=True,
                    input_device_index=int(loopback["index"]),
                    frames_per_buffer=int(rate * 0.01),
                )
            on_started()
            stage = "read_audio"
            last_audio = time.monotonic()
            while not stop_event.is_set():
                available = stream.get_read_available()
                if available > 0:
                    data = bytes(stream.read(available, exception_on_overflow=False))
                    on_audio_block(AudioBlock(time.time(), rate, channels, data))
                    last_audio = time.monotonic()
                    continue
                idle = time.monotonic() - last_audio
                if idle >= IDLE_SILENCE_AFTER_SECONDS:
                    frames = int(idle * rate)
                    on_audio_block(
                        AudioBlock(
                            time.time(), rate, channels, bytes(frames * channels * 2), is_silence=True
                        )
                    )
                    last_audio = time.monotonic()
                time.sleep(POLL_SECONDS)
        except Exception:
            on_error(stage, None)
        finally:
            with PORTAUDIO_LOCK:
                if stream is not None:
                    try:
                        stream.stop_stream()
                    except Exception:
                        pass
                    stream.close()
                audio.terminate()
