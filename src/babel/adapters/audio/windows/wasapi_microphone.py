from __future__ import annotations

from dataclasses import dataclass, field
from threading import Event, RLock
from time import time
from typing import Callable


# PortAudio initialization, termination and stream open/close are not thread-safe;
# starting the microphone and output captures at once crashed the process.
PORTAUDIO_LOCK = RLock()


@dataclass(frozen=True, slots=True)
class InputDevice:
    index: int
    name: str
    channels: int
    sample_rate: int


@dataclass(frozen=True, slots=True)
class AudioBlock:
    timestamp: float
    sample_rate: int
    channels: int
    pcm_s16le: bytes = field(repr=False)
    discontinuity: bool = False
    is_silence: bool = False


def list_wasapi_microphones() -> list[InputDevice]:
    try:
        import pyaudiowpatch as pyaudio
    except ImportError as exc:
        raise RuntimeError("Falta PyAudioWPatch. Instala las dependencias del proyecto.") from exc

    with PORTAUDIO_LOCK:
        return _list_microphones(pyaudio)


def _list_microphones(pyaudio) -> list[InputDevice]:
    audio = pyaudio.PyAudio()
    try:
        wasapi = audio.get_host_api_info_by_type(pyaudio.paWASAPI)
        wasapi_index = int(wasapi["index"])
        devices: list[InputDevice] = []
        for index in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(index)
            channels = int(info.get("maxInputChannels", 0))
            # PyAudioWPatch exposes output loopback endpoints as input devices;
            # those capture system output and must never appear in Babel's mic selector.
            is_loopback = bool(info.get("isLoopbackDevice", False)) or "[loopback]" in str(
                info.get("name", "")
            ).lower()
            if (
                int(info.get("hostApi", -1)) != wasapi_index
                or channels < 1
                or is_loopback
            ):
                continue
            devices.append(
                InputDevice(
                    index=index,
                    name=str(info.get("name", "Dispositivo WASAPI")),
                    channels=min(channels, 2),
                    sample_rate=int(float(info.get("defaultSampleRate", 48000))),
                )
            )
        return devices
    finally:
        audio.terminate()


class WasapiMicrophoneCapture:
    """Reads only the selected WASAPI input endpoint; it never opens output loopback."""

    def __init__(
        self,
        device: InputDevice,
        on_audio_block: Callable[[AudioBlock], None],
        stop_event: Event,
    ):
        self.device = device
        self.on_audio_block = on_audio_block
        self.stop_event = stop_event

    def run(self, on_started: Callable[[], None], on_error: Callable[[], None]) -> None:
        try:
            import pyaudiowpatch as pyaudio
        except ImportError:
            on_error()
            return

        with PORTAUDIO_LOCK:
            audio = pyaudio.PyAudio()
        stream = None
        try:
            with PORTAUDIO_LOCK:
                stream = audio.open(
                    format=pyaudio.paInt16,
                    channels=self.device.channels,
                    rate=self.device.sample_rate,
                    input=True,
                    output=False,
                    input_device_index=self.device.index,
                    frames_per_buffer=1024,
                    start=True,
                )
            on_started()
            while not self.stop_event.is_set():
                data = bytes(stream.read(1024, exception_on_overflow=False))
                block = AudioBlock(
                    timestamp=time(),
                    sample_rate=self.device.sample_rate,
                    channels=self.device.channels,
                    pcm_s16le=data,
                )
                self.on_audio_block(block)
        except Exception:
            on_error()
            self.stop_event.set()
        finally:
            with PORTAUDIO_LOCK:
                if stream is not None:
                    try:
                        stream.stop_stream()
                    except Exception:
                        pass
                    stream.close()
                audio.terminate()
