"""Process-level CPU settings for local inference on Windows.

Both settings adapt to the machine: no CPU model is hard-coded. They must run
before the inference runtimes load, because OpenMP reads its thread count once.
"""

from __future__ import annotations

import ctypes
import os
import sys
from collections.abc import Iterable, MutableMapping
from ctypes import wintypes

RELATION_PROCESSOR_CORE = 0
PROCESS_POWER_THROTTLING = 4
PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1


def logical_processors_in_top_class(cores: Iterable[tuple[int, int]]) -> int | None:
    """Counts logical processors on the fastest cores, from (efficiency class, logical count) pairs.

    On hybrid CPUs the inference threads wait for the slowest participant, so
    restricting the team to the highest efficiency class avoids stragglers. On a
    uniform CPU every core shares the class and every logical processor counts.
    """
    cores = list(cores)
    if not cores:
        return None
    top = max(efficiency for efficiency, _ in cores)
    return sum(logical for efficiency, logical in cores if efficiency == top)


def _processor_cores() -> list[tuple[int, int]]:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    size = wintypes.DWORD(0)
    kernel32.GetLogicalProcessorInformationEx(RELATION_PROCESSOR_CORE, None, ctypes.byref(size))
    buffer = ctypes.create_string_buffer(size.value)
    if not kernel32.GetLogicalProcessorInformationEx(
        RELATION_PROCESSOR_CORE, buffer, ctypes.byref(size)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    cores: list[tuple[int, int]] = []
    offset = 0
    raw = buffer.raw
    while offset < size.value:
        record_size = int.from_bytes(raw[offset + 4 : offset + 8], "little")
        # PROCESSOR_RELATIONSHIP: Flags, EfficiencyClass, Reserved[20], GroupCount, GroupMask[]
        body = offset + 8
        efficiency = raw[body + 1]
        group_count = int.from_bytes(raw[body + 22 : body + 24], "little")
        logical = 0
        mask_size = 8 if sys.maxsize > 2**32 else 4
        group_affinity_size = mask_size + 8  # KAFFINITY Mask, WORD Group, WORD Reserved[3]
        for group in range(group_count):
            start = body + 24 + group * group_affinity_size
            logical += bin(int.from_bytes(raw[start : start + mask_size], "little")).count("1")
        cores.append((efficiency, logical))
        offset += record_size
    return cores


def configure_inference_threads(environ: MutableMapping[str, str] = os.environ) -> int | None:
    """Sets OMP_NUM_THREADS to the fastest cores unless the user already chose a value."""
    if sys.platform != "win32" or environ.get("OMP_NUM_THREADS"):
        return None
    try:
        count = logical_processors_in_top_class(_processor_cores())
    except OSError:
        return None
    if count:
        environ["OMP_NUM_THREADS"] = str(count)
    return count


def disable_power_throttling() -> bool:
    """Opts this process out of Windows EcoQoS so inference is not parked on efficiency cores."""
    if sys.platform != "win32":
        return False

    class ProcessPowerThrottlingState(ctypes.Structure):
        _fields_ = [
            ("Version", wintypes.ULONG),
            ("ControlMask", wintypes.ULONG),
            ("StateMask", wintypes.ULONG),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetProcessInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel32.SetProcessInformation.restype = wintypes.BOOL
    # Control the execution-speed policy and leave its state off: never throttle.
    state = ProcessPowerThrottlingState(
        PROCESS_POWER_THROTTLING_CURRENT_VERSION, PROCESS_POWER_THROTTLING_EXECUTION_SPEED, 0
    )
    return bool(
        kernel32.SetProcessInformation(
            kernel32.GetCurrentProcess(),
            PROCESS_POWER_THROTTLING,
            ctypes.byref(state),
            ctypes.sizeof(state),
        )
    )
