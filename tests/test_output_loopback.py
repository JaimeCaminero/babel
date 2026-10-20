from __future__ import annotations

import sys
import time
import types
import unittest
from threading import Event, Thread
from unittest.mock import patch

from babel.adapters.audio.windows.output_loopback import (
    IDLE_SILENCE_AFTER_SECONDS,
    OutputDevice,
    OutputLoopbackCapture,
)


class _Stream:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks
        self.closed = False

    def get_read_available(self) -> int:
        return len(self._chunks[0]) // 4 if self._chunks else 0

    def read(self, frames: int, exception_on_overflow: bool = True) -> bytes:
        return self._chunks.pop(0)

    def stop_stream(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def _fake_pyaudio(stream: _Stream) -> types.ModuleType:
    module = types.ModuleType("pyaudiowpatch")
    module.paInt16 = 8

    class PyAudio:
        def get_device_info_by_index(self, index: int) -> dict:
            return {"index": index, "name": "Auriculares"}

        def get_wasapi_loopback_analogue_by_dict(self, info: dict) -> dict:
            return {"index": 99, "maxInputChannels": 2, "defaultSampleRate": 48000}

        def open(self, **kwargs) -> _Stream:
            return stream

        def terminate(self) -> None:
            pass

    module.PyAudio = PyAudio
    return module


class PortAudioSerializationTests(unittest.TestCase):
    def test_microphone_and_output_never_initialize_portaudio_at_the_same_time(self) -> None:
        # Concurrent Pa_Initialize crashed the process (0xC0000005) when both captures started.
        from babel.adapters.audio.windows.wasapi_microphone import InputDevice, WasapiMicrophoneCapture

        state = {"inside": 0, "overlaps": 0}
        module = _fake_pyaudio(_Stream([]))
        base = module.PyAudio

        class SlowPyAudio(base):
            def __init__(self) -> None:
                state["inside"] += 1
                state["overlaps"] += state["inside"] > 1
                time.sleep(0.05)
                state["inside"] -= 1

            def open(self, **kwargs):
                class _MicStream(_Stream):
                    def read(self, frames, exception_on_overflow=True):
                        time.sleep(0.01)
                        return b"\x00\x00" * frames

                return _MicStream([]) if kwargs.get("input_device_index") == 1 else _Stream([])

        module.PyAudio = SlowPyAudio
        stop = Event()
        with patch.dict(sys.modules, {"pyaudiowpatch": module}):
            threads = [
                Thread(
                    target=WasapiMicrophoneCapture(InputDevice(1, "Mic", 1, 16000), lambda b: None, stop).run,
                    args=(lambda: None, lambda: None),
                ),
                Thread(
                    target=OutputLoopbackCapture(OutputDevice(3, "Auriculares")).run,
                    args=(stop, lambda: None, lambda b: None, lambda s, c: None),
                ),
            ]
            for thread in threads:
                thread.start()
            time.sleep(0.3)
            stop.set()
            for thread in threads:
                thread.join(timeout=2)
        self.assertEqual(state["overlaps"], 0)


class OutputLoopbackCaptureTests(unittest.TestCase):
    def _run(self, stream: _Stream, seconds: float) -> list:
        blocks, errors, started, stop = [], [], Event(), Event()
        with patch.dict(sys.modules, {"pyaudiowpatch": _fake_pyaudio(stream)}):
            worker = Thread(
                target=OutputLoopbackCapture(OutputDevice(3, "Auriculares")).run,
                args=(stop, started.set, blocks.append, lambda stage, code: errors.append(stage)),
            )
            worker.start()
            time.sleep(seconds)
            stop.set()
            worker.join(timeout=2)
        self.assertTrue(started.is_set())
        self.assertEqual(errors, [])
        self.assertTrue(stream.closed)
        return blocks

    def test_played_audio_is_delivered_with_the_device_format(self) -> None:
        blocks = self._run(_Stream([b"\x01\x00" * 960]), 0.05)
        audio = [block for block in blocks if not block.is_silence]
        self.assertEqual(len(audio), 1)
        self.assertEqual((audio[0].sample_rate, audio[0].channels), (48000, 2))

    def test_idle_device_is_filled_with_silence_so_the_last_sentence_can_close(self) -> None:
        blocks = self._run(_Stream([]), IDLE_SILENCE_AFTER_SECONDS * 3)
        self.assertTrue(blocks)
        self.assertTrue(all(block.is_silence and not any(block.pcm_s16le) for block in blocks))
        filled = sum(len(block.pcm_s16le) for block in blocks) / (2 * 2 * 48000)
        self.assertGreater(filled, IDLE_SILENCE_AFTER_SECONDS)


if __name__ == "__main__":
    unittest.main()
