from __future__ import annotations

import sys
import types
import unittest
from unittest.mock import patch

from babel.adapters.audio.windows.wasapi_microphone import list_wasapi_microphones


class WasapiMicrophoneFilterTests(unittest.TestCase):
    def test_loopback_devices_are_never_offered_as_microphones(self) -> None:
        entries = [
            {
                "index": 0,
                "name": "Micrófono USB",
                "hostApi": 4,
                "maxInputChannels": 2,
                "defaultSampleRate": 48000,
            },
            {
                "index": 1,
                "name": "Altavoces [Loopback]",
                "hostApi": 4,
                "maxInputChannels": 2,
                "defaultSampleRate": 48000,
                "isLoopbackDevice": True,
            },
            {
                "index": 2,
                "name": "Stereo Mix",
                "hostApi": 4,
                "maxInputChannels": 2,
                "defaultSampleRate": 48000,
                "isLoopbackDevice": True,
            },
            {
                "index": 3,
                "name": "Salida HDMI",
                "hostApi": 4,
                "maxInputChannels": 0,
                "defaultSampleRate": 48000,
            },
            {
                "index": 4,
                "name": "Micrófono no WASAPI",
                "hostApi": 2,
                "maxInputChannels": 1,
                "defaultSampleRate": 44100,
            },
        ]

        class FakeAudio:
            def get_host_api_info_by_type(self, host_api_type: int) -> dict[str, int]:
                if host_api_type != 13:
                    raise AssertionError("La enumeración debe consultar WASAPI")
                return {"index": 4}

            def get_device_count(self) -> int:
                return len(entries)

            def get_device_info_by_index(self, index: int) -> dict[str, object]:
                return entries[index]

            def terminate(self) -> None:
                pass

        fake_portaudio = types.SimpleNamespace(PyAudio=FakeAudio, paWASAPI=13)
        with patch.dict(sys.modules, {"pyaudiowpatch": fake_portaudio}):
            devices = list_wasapi_microphones()

        self.assertEqual([device.index for device in devices], [0])
        self.assertEqual(devices[0].name, "Micrófono USB")


if __name__ == "__main__":
    unittest.main()
