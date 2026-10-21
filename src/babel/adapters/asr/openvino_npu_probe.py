"""Opt-in OpenVINO NPU device probe and static ONNX smoke hook.

This module is deliberately separate from the active NeMo-Speech.cpp ASR path.
It only compiles for an explicitly selected NPU device and refuses execution
unless OpenVINO reports that the compiled model is running on an NPU.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sys
from typing import Any, Sequence


NPU_TARGET = "NPU"


class NpuProbeError(RuntimeError):
    gate = "probe"


class InvalidTargetError(NpuProbeError):
    gate = "target"


class NpuUnavailableError(NpuProbeError):
    gate = "npu_detection"


class NpuDriverUnavailableError(NpuProbeError):
    gate = "driver"


class NpuModelError(NpuProbeError):
    gate = "model"


class NpuCompileError(NpuProbeError):
    gate = "compile"


class EffectiveDeviceError(NpuProbeError):
    gate = "effective_device"


@dataclass(frozen=True)
class NpuDeviceReport:
    target: str
    device_id: str
    full_name: str | None
    architecture: str | None
    driver_version: str
    pci_info: str | None


@dataclass(frozen=True)
class OnnxSmokeReport:
    requested_device: str
    execution_devices: tuple[str, ...]
    output_shapes: dict[str, tuple[int, ...]]


def _require_npu_target(target_device: str) -> None:
    if target_device != NPU_TARGET:
        raise InvalidTargetError(
            f"Solo se admite el destino explícito {NPU_TARGET!r}; recibido {target_device!r}."
        )


def _is_npu_device(device_name: str) -> bool:
    normalized = device_name.strip().upper()
    return normalized == NPU_TARGET or normalized.startswith(f"{NPU_TARGET}.")


def _device_names(core: Any) -> tuple[str, ...]:
    devices = core.available_devices
    if callable(devices):
        devices = devices()
    return tuple(str(device) for device in devices)


def _query_optional_property(core: Any, device_id: str, property_name: str) -> str | None:
    try:
        value = core.get_property(device_id, property_name)
    except Exception:
        return None
    if value is None:
        return None
    rendered = str(value).strip()
    return rendered or None


def probe_npu(core: Any, *, target_device: str) -> NpuDeviceReport:
    """Verify that OpenVINO enumerates an NPU and can read its driver version."""

    _require_npu_target(target_device)
    devices = _device_names(core)
    npu_devices = sorted(device for device in devices if _is_npu_device(device))
    if not npu_devices:
        rendered = ", ".join(devices) if devices else "ninguno"
        raise NpuUnavailableError(
            f"OpenVINO no detectó una NPU. Dispositivos enumerados: {rendered}. "
            "No se intentó CPU ni GPU."
        )

    device_id = npu_devices[0]
    driver_version = _query_optional_property(core, device_id, "NPU_DRIVER_VERSION")
    if not driver_version:
        raise NpuDriverUnavailableError(
            f"OpenVINO enumeró {device_id}, pero no pudo verificar NPU_DRIVER_VERSION."
        )

    return NpuDeviceReport(
        target=target_device,
        device_id=device_id,
        full_name=_query_optional_property(core, device_id, "FULL_DEVICE_NAME"),
        architecture=_query_optional_property(core, device_id, "DEVICE_ARCHITECTURE"),
        driver_version=driver_version,
        pci_info=_query_optional_property(core, device_id, "DEVICE_PCI_INFO"),
    )


def _port_shape(port: Any) -> tuple[int, ...]:
    partial_shape = getattr(port, "partial_shape", None)
    if partial_shape is None:
        get_partial_shape = getattr(port, "get_partial_shape", None)
        if callable(get_partial_shape):
            partial_shape = get_partial_shape()
    if partial_shape is None:
        raise NpuModelError("OpenVINO no expuso la forma de una entrada ONNX.")

    is_static = getattr(partial_shape, "is_static", False)
    if callable(is_static):
        is_static = is_static()
    if not is_static:
        name = _port_name(port, 0)
        raise NpuModelError(
            f"La entrada {name!r} tiene forma dinámica; el smoke NPU exige formas estáticas."
        )

    shape: list[int] = []
    try:
        dimensions = list(partial_shape)
    except TypeError as exc:
        raise NpuModelError("No se pudieron leer las dimensiones estáticas del ONNX.") from exc
    for dimension in dimensions:
        get_length = getattr(dimension, "get_length", None)
        length = get_length() if callable(get_length) else int(dimension)
        if length < 0:
            raise NpuModelError("El ONNX contiene una dimensión no estática.")
        shape.append(length)
    return tuple(shape)


def _port_name(port: Any, index: int) -> str:
    name = getattr(port, "any_name", None)
    if callable(name):
        name = name()
    if name:
        return str(name)
    get_any_name = getattr(port, "get_any_name", None)
    if callable(get_any_name):
        try:
            return str(get_any_name())
        except Exception:
            pass
    return f"input_{index}"


def _port_numpy_dtype(port: Any, numpy_module: Any) -> Any:
    element_type = getattr(port, "element_type", None)
    if element_type is None:
        get_element_type = getattr(port, "get_element_type", None)
        if callable(get_element_type):
            element_type = get_element_type()
    to_dtype = getattr(element_type, "to_dtype", None)
    if callable(to_dtype):
        try:
            return to_dtype()
        except Exception as exc:
            raise NpuModelError("No se pudo convertir el tipo ONNX a un dtype de NumPy.") from exc
    try:
        return numpy_module.dtype(str(element_type))
    except Exception as exc:
        raise NpuModelError("No se pudo determinar el tipo NumPy de una entrada ONNX.") from exc


def _execution_devices(compiled_model: Any) -> tuple[str, ...]:
    try:
        value = compiled_model.get_property("EXECUTION_DEVICES")
    except Exception as exc:
        raise EffectiveDeviceError(
            "OpenVINO no permitió verificar EXECUTION_DEVICES; se cancela la inferencia."
        ) from exc
    if isinstance(value, str):
        devices = (value,)
    else:
        try:
            devices = tuple(str(device) for device in value)
        except TypeError:
            devices = ()
    if not devices:
        raise EffectiveDeviceError(
            "OpenVINO devolvió una lista EXECUTION_DEVICES vacía; se cancela la inferencia."
        )
    if any(not _is_npu_device(device) for device in devices):
        raise EffectiveDeviceError(
            "La ejecución efectiva no es exclusivamente NPU: " + ", ".join(devices)
        )
    return devices


def smoke_static_onnx_on_npu(
    core: Any,
    onnx_path: Path,
    *,
    target_device: str,
    device_id: str,
    numpy_module: Any | None = None,
) -> OnnxSmokeReport:
    """Compile and run a caller-supplied static ONNX using only the detected NPU."""

    _require_npu_target(target_device)
    if not _is_npu_device(device_id):
        raise InvalidTargetError(f"El id de dispositivo no es NPU: {device_id!r}.")
    available = _device_names(core)
    if device_id not in available:
        raise NpuUnavailableError(
            f"El dispositivo NPU {device_id!r} ya no aparece entre los dispositivos disponibles."
        )
    if not onnx_path.is_file():
        raise NpuModelError(f"No existe el archivo ONNX local indicado: {onnx_path}.")

    try:
        model = core.read_model(str(onnx_path))
    except Exception as exc:
        raise NpuModelError(f"OpenVINO no pudo leer el ONNX local: {exc}") from exc

    inputs = list(model.inputs)
    if not inputs:
        raise NpuModelError("El ONNX no declara entradas para el smoke.")
    shapes = [_port_shape(port) for port in inputs]

    try:
        compiled_model = core.compile_model(model, device_id)
    except Exception as exc:
        raise NpuCompileError(f"La compilación explícita en {device_id} falló: {exc}") from exc

    execution_devices = _execution_devices(compiled_model)

    if numpy_module is None:
        try:
            import numpy as numpy_module
        except ImportError as exc:
            raise NpuModelError("El smoke ONNX requiere NumPy, ya incluido en Babel.") from exc

    infer_inputs: dict[Any, Any] = {}
    for port, shape in zip(inputs, shapes, strict=True):
        try:
            infer_inputs[port] = numpy_module.zeros(
                shape, dtype=_port_numpy_dtype(port, numpy_module)
            )
        except NpuModelError:
            raise
        except Exception as exc:
            raise NpuModelError(f"No se pudo preparar en memoria la entrada ONNX: {exc}") from exc

    try:
        outputs = compiled_model(infer_inputs)
        output_shapes = {
            str(output): tuple(int(size) for size in numpy_module.asarray(value).shape)
            for output, value in outputs.items()
        }
    except Exception as exc:
        raise NpuCompileError(f"La inferencia del smoke explícito en {device_id} falló: {exc}") from exc

    return OnnxSmokeReport(
        requested_device=target_device,
        execution_devices=execution_devices,
        output_shapes=output_shapes,
    )


def _create_openvino_core() -> Any:
    try:
        import openvino as ov
    except ImportError as exc:
        raise NpuProbeError(
            "Falta OpenVINO. Instala el extra opcional de esta rama: "
            "uv sync --extra openvino-npu."
        ) from exc
    return ov.Core()


def main(argv: Sequence[str] | None = None, *, core_factory: Any | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sonda local OpenVINO para NPU; nunca cambia a CPU o GPU."
    )
    parser.add_argument(
        "--device",
        required=True,
        choices=(NPU_TARGET,),
        help="Destino explícito obligatorio. El único destino admitido es NPU.",
    )
    parser.add_argument(
        "--onnx",
        type=Path,
        help="ONNX estático local opcional para compilar y ejecutar un smoke en la NPU.",
    )
    args = parser.parse_args(argv)

    try:
        core = core_factory() if core_factory is not None else _create_openvino_core()
        device_report = probe_npu(core, target_device=args.device)
        payload: dict[str, Any] = {
            "status": "npu_detected",
            "device": asdict(device_report),
            "inference_performed": False,
        }
        if args.onnx is not None:
            smoke_report = smoke_static_onnx_on_npu(
                core,
                args.onnx,
                target_device=args.device,
                device_id=device_report.device_id,
            )
            payload.update(
                {
                    "status": "npu_smoke_passed",
                    "inference_performed": True,
                    "smoke": asdict(smoke_report),
                }
            )
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        gate = exc.gate if isinstance(exc, NpuProbeError) else "runtime_or_probe"
        print(
            json.dumps(
                {
                    "status": "failed",
                    "gate": gate,
                    "error": f"{type(exc).__name__}: {exc}",
                    "inference_performed": False,
                },
                ensure_ascii=False,
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
