# OpenVINO NPU experiment (T-88)

This branch contains an opt-in hardware probe and an optional static ONNX smoke hook. It does not change Babel's active NeMo-Speech.cpp ASR route, its CPU behavior, or session defaults. The active streaming configuration remains `RNNT_RIGHT_CONTEXT=1` and 300 ms endpoint silence.

## Device probe

Install this branch's optional OpenVINO dependency, then run the probe from the repository root:

```powershell
uv sync --extra openvino-npu --locked
.\.venv\Scripts\python.exe -m babel.adapters.asr.openvino_npu_probe --device NPU
```

The `--device NPU` argument is mandatory. The probe reports the enumerated NPU and driver version, or exits with a visible failure gate. It never selects CPU, GPU, `AUTO`, or `HETERO`.

## Optional ONNX smoke

The hook accepts only a caller-supplied local ONNX file. It rejects dynamic input shapes, compiles for the detected NPU device only, checks OpenVINO's `EXECUTION_DEVICES` property, and then runs zero-valued input buffers in memory. It reports output shapes and does not save model outputs, audio, or text.

```powershell
.\.venv\Scripts\python.exe -m babel.adapters.asr.openvino_npu_probe --device NPU --onnx .\path\to\local-static-model.onnx
```

This hook does not export, download, or run Nemotron. It does not establish that Nemotron's graph is supported or that ASR works on an NPU.

## Compatibility and verification status

Intel lists the Core Ultra 7 255U as Arrow Lake with an Intel AI Boost NPU, 12 NPU TOPS, and OpenVINO framework support ([Intel ARK](https://www.intel.com/content/www/us/en/products/sku/241860/intel-core-ultra-7-processor-255u-12m-cache-up-to-5-20-ghz/specifications.html)). OpenVINO's NPU plugin lists Arrow Lake NPU 3720 on Windows 11 and requires an NPU driver ([supported platforms and plugin](https://github.com/openvinotoolkit/openvino/blob/master/src/plugins/intel_npu/README.md), [NPU device documentation](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html)). The OpenVINO 2026 guide describes dynamic NPU shapes as experimental and starting from NPU 40XX/Lunar Lake, so this smoke requires static input shapes rather than assuming dynamic-shape support on Arrow Lake.

These compatibility statements do not prove that the target laptop's driver is installed or that Babel's ASR graph compiles for its NPU. The target laptop's Windows version and live device enumeration still need confirmation.

T-88 remains blocked until the probe and a compatible export are run on the target Core Ultra 7 255U, with GPU execution excluded, and OpenVINO verifies the effective device. The current reference workstation is not evidence of target-laptop NPU execution. No latency or acceleration claim is made.
