from __future__ import annotations

import ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from babel.adapters.asr.nemo_speech_cpp import (
    MODEL_GLOB,
    NeMoRuntimeOptions,
    NeMoStreamingRecognizer,
    _BackendConfig,
    _EndpointingConfig,
    _ModelConfig,
    _RecognitionOptions,
    _RecognizerConfig,
    _StreamingConfig,
    find_model_path,
)


class _FakeResult:
    def __init__(self, text: str, is_final: bool = False, audio_processed: float = 0.16) -> None:
        self.text = text
        self.is_final = is_final
        self.audio_processed = audio_processed


class _FakeApi:
    def __init__(self) -> None:
        self.languages: list[str] = []
        self.closed_streams: list[object] = []
        self.destroyed_recognizers: list[object] = []
        self.pushed: list[tuple[np.ndarray, int]] = []
        self.recognizer_options: NeMoRuntimeOptions | None = None
        self.offline_calls: list[tuple[np.ndarray, str, int]] = []

    def create_recognizer(
        self, model_path: Path, options: NeMoRuntimeOptions | None = None
    ) -> object:
        self.model_path = model_path
        self.recognizer_options = options or NeMoRuntimeOptions()
        return object()

    def open_stream(self, recognizer: object, language_code: str) -> object:
        self.languages.append(language_code)
        return object()

    def push_and_drain(self, stream: object, samples: np.ndarray, sample_rate: int):
        self.pushed.append((samples.copy(), sample_rate))
        return [_FakeResult("hola", False), _FakeResult("hola", True)]

    def recognize_f32(
        self, recognizer: object, samples: np.ndarray, language_code: str, sample_rate: int
    ) -> str:
        self.offline_calls.append((samples.copy(), language_code, sample_rate))
        return "hola offline"

    def close_stream(self, stream: object) -> None:
        self.closed_streams.append(stream)

    def destroy_recognizer(self, recognizer: object) -> None:
        self.destroyed_recognizers.append(recognizer)


class NeMoStreamingAdapterTests(unittest.TestCase):
    def test_ctypes_layout_matches_installed_c_abi_header(self) -> None:
        self.assertEqual(ctypes.sizeof(_BackendConfig), 16)
        self.assertEqual(ctypes.sizeof(_ModelConfig), 24)
        self.assertEqual(ctypes.sizeof(_StreamingConfig), 24)
        self.assertEqual(ctypes.sizeof(_EndpointingConfig), 16)
        self.assertEqual(ctypes.sizeof(_RecognizerConfig), 80)
        self.assertEqual(ctypes.sizeof(_RecognitionOptions), 72)

    def test_model_lookup_returns_pinned_gguf_inside_model_store(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "asr" / "nemo-speech" / "nvidia" / "nemotron-3.5-asr-streaming-0.6b" / "hash" / "model.q8_0.gguf"
            model.parent.mkdir(parents=True)
            model.write_bytes(b"test")

            self.assertIn("asr/nemo-speech", MODEL_GLOB)
            self.assertEqual(find_model_path(root), model)

    def test_experiment_matrix_is_opt_in_and_does_not_change_baseline_options(self) -> None:
        baseline = NeMoRuntimeOptions()
        matrix = NeMoRuntimeOptions.experiment_matrix()

        self.assertEqual((baseline.rnnt_right_context, baseline.endpoint_silence_ms), (1, 300))
        self.assertEqual(
            [(item.rnnt_right_context, item.endpoint_silence_ms) for item in matrix],
            [(1, 300), (1, 800), (3, 300), (3, 800), (6, 300), (6, 800)],
        )
        self.assertNotEqual(baseline, matrix[1])

    def test_runtime_configuration_is_applied_only_when_explicit(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "runtime" / "bin").mkdir(parents=True)
            (root / "runtime" / "bin" / "nemo_speech_asr_c.dll").write_bytes(b"stub")
            model = root / "model.gguf"
            model.write_bytes(b"stub")
            api = _FakeApi()
            options = NeMoRuntimeOptions(rnnt_right_context=6, endpoint_silence_ms=800)

            NeMoStreamingRecognizer(root / "runtime", model, api=api, options=options)  # type: ignore[arg-type]

            self.assertEqual(api.recognizer_options, options)

    def test_cpu_streaming_language_and_handles_are_explicit(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "runtime" / "bin").mkdir(parents=True)
            (root / "runtime" / "bin" / "nemo_speech_asr_c.dll").write_bytes(b"stub")
            model = root / "model.gguf"
            model.write_bytes(b"stub")
            api = _FakeApi()
            recognizer = NeMoStreamingRecognizer(root / "runtime", model, api=api)  # type: ignore[arg-type]
            stream = recognizer.open_stream("es-ES")

            results = stream.push(np.zeros(2560, dtype=np.float32))
            stream.close()
            stream.close()
            recognizer.close()
            recognizer.close()

            self.assertEqual(api.languages, ["es-ES"])
            self.assertEqual(len(api.pushed), 1)
            self.assertEqual(api.pushed[0][1], 16000)
            self.assertEqual([result.text for result in results], ["hola", "hola"])
            self.assertEqual(len(api.closed_streams), 1)
            self.assertEqual(len(api.destroyed_recognizers), 1)

    def test_unsupported_language_and_closed_stream_are_rejected(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "runtime" / "bin").mkdir(parents=True)
            (root / "runtime" / "bin" / "nemo_speech_asr_c.dll").write_bytes(b"stub")
            model = root / "model.gguf"
            model.write_bytes(b"stub")
            recognizer = NeMoStreamingRecognizer(root / "runtime", model, api=_FakeApi())  # type: ignore[arg-type]

            with self.assertRaises(ValueError):
                recognizer.open_stream("fr-FR")
            stream = recognizer.open_stream("en-US")
            stream.close()
            with self.assertRaises(RuntimeError):
                stream.push(np.zeros(1, dtype=np.float32))
            recognizer.close()

    def test_offline_recognize_uses_language_and_float_samples(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "runtime" / "bin").mkdir(parents=True)
            (root / "runtime" / "bin" / "nemo_speech_asr_c.dll").write_bytes(b"stub")
            model = root / "model.gguf"
            model.write_bytes(b"stub")
            api = _FakeApi()
            recognizer = NeMoStreamingRecognizer(root / "runtime", model, api=api)  # type: ignore[arg-type]
            samples = np.linspace(-0.1, 0.1, 1600, dtype=np.float32)

            result = recognizer.recognize_f32(samples, "es-ES")

            self.assertEqual(result, "hola offline")
            self.assertEqual(len(api.offline_calls), 1)
            actual, language, sample_rate = api.offline_calls[0]
            np.testing.assert_array_equal(actual, samples)
            self.assertEqual(language, "es-ES")
            self.assertEqual(sample_rate, 16000)
            recognizer.close()

    def test_offline_recognize_rejects_unsupported_language(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "runtime" / "bin").mkdir(parents=True)
            (root / "runtime" / "bin" / "nemo_speech_asr_c.dll").write_bytes(b"stub")
            model = root / "model.gguf"
            model.write_bytes(b"stub")
            recognizer = NeMoStreamingRecognizer(root / "runtime", model, api=_FakeApi())  # type: ignore[arg-type]

            with self.assertRaises(ValueError):
                recognizer.recognize_f32(np.zeros(100, dtype=np.float32), "fr-FR")

            recognizer.close()


if __name__ == "__main__":
    unittest.main()
