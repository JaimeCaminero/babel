from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from contextlib import redirect_stderr
from io import StringIO

from babel.adapters.asr.openvino_npu_probe import (
    EffectiveDeviceError,
    InvalidTargetError,
    NpuCompileError,
    NpuDriverUnavailableError,
    NpuModelError,
    NpuUnavailableError,
    main,
    probe_npu,
    smoke_static_onnx_on_npu,
)


class _FakePartialShape(list):
    is_static = True


class _FakeDynamicShape:
    is_static = False


class _FakeElementType:
    def to_dtype(self):
        return "float32"


class _FakePort:
    any_name = "features"
    partial_shape = _FakePartialShape([1, 4])
    element_type = _FakeElementType()


class _FakeModel:
    inputs = [_FakePort()]


class _FakeArray:
    def __init__(self, shape):
        self.shape = tuple(shape)


class _FakeNumpy:
    @staticmethod
    def zeros(shape, dtype=None):
        return _FakeArray(shape)

    @staticmethod
    def asarray(value):
        return value


class _FakeCompiledModel:
    def __init__(self, execution_devices):
        self.execution_devices = execution_devices
        self.inference_inputs = None

    def get_property(self, name):
        if name != "EXECUTION_DEVICES":
            raise KeyError(name)
        return self.execution_devices

    def __call__(self, inputs):
        self.inference_inputs = inputs
        return {"logits": _FakeArray((1, 4, 2))}


class _FakeCore:
    def __init__(self, available_devices=("CPU", "NPU.0"), execution_devices=("NPU.0",)):
        self.available_devices = list(available_devices)
        self.execution_devices = execution_devices
        self.compile_calls = []
        self.compiled_model = _FakeCompiledModel(execution_devices)
        self.properties = {
            "NPU_DRIVER_VERSION": "test-driver",
            "FULL_DEVICE_NAME": "Intel NPU test device",
            "DEVICE_ARCHITECTURE": "test-architecture",
            "DEVICE_PCI_INFO": "test-pci-info",
        }

    def get_property(self, device_id, property_name):
        if device_id not in self.available_devices:
            raise KeyError(device_id)
        if property_name not in self.properties:
            raise KeyError(property_name)
        return self.properties[property_name]

    def read_model(self, path):
        return _FakeModel()

    def compile_model(self, model, device_id):
        self.compile_calls.append((model, device_id))
        return self.compiled_model


class OpenVinoNpuProbeTests(unittest.TestCase):
    def test_probe_requires_explicit_target_argument(self):
        with self.assertRaises(TypeError):
            probe_npu(_FakeCore())

    def test_cli_requires_explicit_npu_target(self):
        core_factory_calls = []
        for argv in ([], ["--device", "CPU"]):
            with self.subTest(argv=argv):
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    main(argv, core_factory=lambda: core_factory_calls.append(True))
        self.assertEqual(core_factory_calls, [])

    def test_probe_rejects_cpu_or_gpu_target(self):
        core = _FakeCore()
        for target in ("CPU", "GPU", "AUTO", "HETERO:NPU,CPU"):
            with self.subTest(target=target):
                with self.assertRaises(InvalidTargetError):
                    probe_npu(core, target_device=target)
        self.assertEqual(core.compile_calls, [])

    def test_missing_npu_fails_without_compilation_or_fallback(self):
        core = _FakeCore(available_devices=("CPU", "GPU.0"))
        with self.assertRaises(NpuUnavailableError):
            probe_npu(core, target_device="NPU")
        self.assertEqual(core.compile_calls, [])

    def test_probe_reports_detected_npu_and_driver(self):
        report = probe_npu(_FakeCore(), target_device="NPU")
        self.assertEqual(report.device_id, "NPU.0")
        self.assertEqual(report.driver_version, "test-driver")
        self.assertEqual(report.target, "NPU")

    def test_probe_fails_if_driver_version_cannot_be_verified(self):
        core = _FakeCore()
        core.properties.pop("NPU_DRIVER_VERSION")
        with self.assertRaises(NpuDriverUnavailableError):
            probe_npu(core, target_device="NPU")

    def test_smoke_compiles_only_on_detected_npu_and_reports_shapes(self):
        core = _FakeCore()
        with TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "local-static.onnx"
            model_path.write_bytes(b"test fixture")
            report = smoke_static_onnx_on_npu(
                core,
                model_path,
                target_device="NPU",
                device_id="NPU.0",
                numpy_module=_FakeNumpy,
            )

        self.assertEqual(core.compile_calls[0][1], "NPU.0")
        self.assertEqual(report.execution_devices, ("NPU.0",))
        self.assertEqual(report.output_shapes["logits"], (1, 4, 2))
        self.assertIsNotNone(core.compiled_model.inference_inputs)

    def test_smoke_rejects_cpu_gpu_or_mixed_execution_before_inference(self):
        for execution_devices in (("CPU",), ("GPU.0",), ("NPU.0", "CPU")):
            with self.subTest(execution_devices=execution_devices):
                core = _FakeCore(execution_devices=execution_devices)
                with TemporaryDirectory() as temporary:
                    model_path = Path(temporary) / "local-static.onnx"
                    model_path.write_bytes(b"test fixture")
                    with self.assertRaises(EffectiveDeviceError):
                        smoke_static_onnx_on_npu(
                            core,
                            model_path,
                            target_device="NPU",
                            device_id="NPU.0",
                            numpy_module=_FakeNumpy,
                        )
                self.assertIsNone(core.compiled_model.inference_inputs)

    def test_npu_compile_failure_does_not_retry_on_another_device(self):
        class FailingNpuCore(_FakeCore):
            def compile_model(self, model, device_id):
                self.compile_calls.append((model, device_id))
                raise RuntimeError("unsupported ONNX operation")

        core = FailingNpuCore()
        with TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "local-static.onnx"
            model_path.write_bytes(b"test fixture")
            with self.assertRaises(NpuCompileError):
                smoke_static_onnx_on_npu(
                    core,
                    model_path,
                    target_device="NPU",
                    device_id="NPU.0",
                    numpy_module=_FakeNumpy,
                )
        self.assertEqual(len(core.compile_calls), 1)
        self.assertEqual(core.compile_calls[0][1], "NPU.0")

    def test_smoke_rejects_dynamic_model_before_compiling(self):
        class DynamicModel:
            inputs = [type("Port", (), {"partial_shape": _FakeDynamicShape()})()]

        core = _FakeCore()
        core.read_model = lambda path: DynamicModel()
        with TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "dynamic.onnx"
            model_path.write_bytes(b"test fixture")
            with self.assertRaises(NpuModelError):
                smoke_static_onnx_on_npu(
                    core,
                    model_path,
                    target_device="NPU",
                    device_id="NPU.0",
                    numpy_module=_FakeNumpy,
                )
        self.assertEqual(core.compile_calls, [])

    def test_smoke_refuses_unverified_device_identifier(self):
        core = _FakeCore()
        with TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "local-static.onnx"
            model_path.write_bytes(b"test fixture")
            with self.assertRaises(InvalidTargetError):
                smoke_static_onnx_on_npu(
                    core,
                    model_path,
                    target_device="NPU",
                    device_id="CPU",
                    numpy_module=_FakeNumpy,
                )
        self.assertEqual(core.compile_calls, [])


if __name__ == "__main__":
    unittest.main()
