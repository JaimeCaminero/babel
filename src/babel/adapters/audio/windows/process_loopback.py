"""Windows process-loopback capture for the active Microsoft Teams process.

PCM blocks are short-lived and delivered to the caller. This adapter does not
write audio, transcripts, or participant data to disk.
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import time
from collections.abc import Callable
from ctypes import wintypes
from threading import Event

from babel.adapters.audio.windows.wasapi_microphone import AudioBlock


HRESULT = ctypes.c_long
DWORD = wintypes.DWORD
ULONG = wintypes.ULONG
WORD = wintypes.WORD
UINT32 = ctypes.c_uint32
UINT64 = ctypes.c_uint64
REFERENCE_TIME = ctypes.c_int64

S_OK = 0
VT_BLOB = 0x41
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
PROCESS_LOOPBACK = 1
PROCESS_LOOPBACK_INCLUDE_TREE = 0
AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM = 0x80000000
AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY = 0x08000000
AUDCLNT_BUFFERFLAGS_SILENT = 0x00000002

_PROCESS_LOOPBACK_FAILURE_STAGES = {
    "CoInitializeEx": "initialize_com",
    "ActivateAudioInterfaceAsync": "activate_process_loopback",
    "Activación de process-loopback": "activate_process_loopback",
    "IAudioClient.Initialize": "initialize_audio_client",
    "IAudioClient.GetService": "get_capture_service",
    "IAudioClient.Start": "start_capture",
    "GetNextPacketSize": "read_packet_size",
    "IAudioCaptureClient.GetBuffer": "read_audio",
    "IAudioCaptureClient.ReleaseBuffer": "release_audio_buffer",
}


class ProcessLoopbackError(OSError):
    """A Windows audio failure reduced to a safe operation code and HRESULT."""

    def __init__(self, failure_stage: str, failure_code: int) -> None:
        self.failure_stage = failure_stage
        self.failure_code = failure_code
        super().__init__(f"Windows audio operation failed (HRESULT 0x{failure_code:08X})")


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, value: str) -> "GUID":
        import uuid

        parsed = uuid.UUID(value.strip("{}"))
        return cls.from_buffer_copy(parsed.bytes_le)


class ProcessEntry32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", DWORD),
        ("cntUsage", DWORD),
        ("th32ProcessID", DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", DWORD),
        ("cntThreads", DWORD),
        ("th32ParentProcessID", DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class ProcessLoopbackParams(ctypes.Structure):
    _fields_ = [("TargetProcessId", DWORD), ("ProcessLoopbackMode", ctypes.c_int)]


class AudioClientActivationParams(ctypes.Structure):
    _fields_ = [("ActivationType", ctypes.c_int), ("ProcessLoopbackParams", ProcessLoopbackParams)]


class Blob(ctypes.Structure):
    _fields_ = [("cbSize", DWORD), ("pBlobData", ctypes.c_void_p)]


class PropVariantBlob(ctypes.Structure):
    _fields_ = [
        ("vt", WORD),
        ("wReserved1", WORD),
        ("wReserved2", WORD),
        ("wReserved3", WORD),
        ("blob", Blob),
    ]


class WaveFormatEx(ctypes.Structure):
    _pack_ = 2
    _fields_ = [
        ("wFormatTag", WORD),
        ("nChannels", WORD),
        ("nSamplesPerSec", DWORD),
        ("nAvgBytesPerSec", DWORD),
        ("nBlockAlign", WORD),
        ("wBitsPerSample", WORD),
        ("cbSize", WORD),
    ]


def check_hr(hr: int, operation: str) -> None:
    if hr < 0:
        code = ctypes.c_uint32(hr).value
        stage = _PROCESS_LOOPBACK_FAILURE_STAGES.get(operation, "windows_audio")
        raise ProcessLoopbackError(stage, code)


def process_snapshot() -> dict[int, tuple[int, str]]:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [DWORD, DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ProcessEntry32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ProcessEntry32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(entry)
        if not kernel32.Process32FirstW(handle, ctypes.byref(entry)):
            raise ctypes.WinError(ctypes.get_last_error())
        processes: dict[int, tuple[int, str]] = {}
        while True:
            processes[int(entry.th32ProcessID)] = (int(entry.th32ParentProcessID), entry.szExeFile)
            if not kernel32.Process32NextW(handle, ctypes.byref(entry)):
                break
        return processes
    finally:
        kernel32.CloseHandle(handle)


def find_teams_root(explicit_pid: int | None) -> int:
    processes = process_snapshot()
    if explicit_pid is not None:
        if explicit_pid not in processes:
            raise RuntimeError(f"No existe un proceso con PID {explicit_pid}.")
        return explicit_pid

    teams = {
        pid: parent
        for pid, (parent, name) in processes.items()
        if name.casefold() in {"ms-teams.exe", "teams.exe"}
    }
    roots = sorted(pid for pid, parent in teams.items() if parent not in teams)
    if not roots:
        raise RuntimeError("No encuentro el proceso de Teams (ms-teams.exe / teams.exe).")
    if len(roots) != 1:
        raise RuntimeError(
            "Hay varias instancias raíz de Teams; no elegiré una automáticamente. "
            f"PID candidatos: {', '.join(map(str, roots))}."
        )
    return roots[0]


def com_method(pointer: int, index: int, restype: object, *argtypes: object):
    vtable = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable[index])


def release_com(pointer: int | None) -> None:
    if pointer:
        com_method(pointer, 2, ULONG)(pointer)


def activate_process_loopback(pid: int) -> tuple[int, object, object]:
    iid_unknown = GUID.parse("00000000-0000-0000-C000-000000000046")
    iid_handler = GUID.parse("41D949AB-9862-444A-80F6-C261334DA5EB")
    iid_agile_object = GUID.parse("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")
    iid_marshal = GUID.parse("00000003-0000-0000-C000-000000000046")
    iid_audio_client = GUID.parse("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2")

    activation = AudioClientActivationParams(
        PROCESS_LOOPBACK,
        ProcessLoopbackParams(pid, PROCESS_LOOPBACK_INCLUDE_TREE),
    )
    activation_storage = ctypes.create_string_buffer(ctypes.sizeof(activation))
    ctypes.memmove(activation_storage, ctypes.byref(activation), ctypes.sizeof(activation))
    prop = PropVariantBlob(VT_BLOB, 0, 0, 0, Blob(ctypes.sizeof(activation), ctypes.addressof(activation_storage)))

    class HandlerVTable(ctypes.Structure):
        _fields_ = [
            ("QueryInterface", ctypes.c_void_p),
            ("AddRef", ctypes.c_void_p),
            ("Release", ctypes.c_void_p),
            ("ActivateCompleted", ctypes.c_void_p),
        ]

    class Handler(ctypes.Structure):
        _fields_ = [("lpVtbl", ctypes.POINTER(HandlerVTable))]

    event = __import__("threading").Event()
    state: dict[str, int] = {"refs": 1, "audio_client": 0, "activation_hr": -1}
    marshaler_pointer = ctypes.c_void_p()

    @ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))
    def query_interface(this, riid, result):
        if not riid or not result:
            return ctypes.c_long(0x80004003).value  # E_POINTER
        if ctypes.string_at(riid, ctypes.sizeof(GUID)) in {
            ctypes.string_at(ctypes.byref(iid_unknown), ctypes.sizeof(GUID)),
            ctypes.string_at(ctypes.byref(iid_handler), ctypes.sizeof(GUID)),
            ctypes.string_at(ctypes.byref(iid_agile_object), ctypes.sizeof(GUID)),
        }:
            result[0] = this
            state["refs"] += 1
            return S_OK
        if (
            marshaler_pointer.value
            and ctypes.string_at(riid, ctypes.sizeof(GUID))
            == ctypes.string_at(ctypes.byref(iid_marshal), ctypes.sizeof(GUID))
        ):
            query_ftm = com_method(
                marshaler_pointer.value,
                0,
                HRESULT,
                ctypes.POINTER(GUID),
                ctypes.POINTER(ctypes.c_void_p),
            )
            return query_ftm(marshaler_pointer.value, riid, result)
        result[0] = None
        return ctypes.c_long(0x80004002).value  # E_NOINTERFACE

    @ctypes.WINFUNCTYPE(ULONG, ctypes.c_void_p)
    def add_ref(this):
        state["refs"] += 1
        return state["refs"]

    @ctypes.WINFUNCTYPE(ULONG, ctypes.c_void_p)
    def release(this):
        state["refs"] = max(0, state["refs"] - 1)
        return state["refs"]

    @ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.c_void_p)
    def activate_completed(this, operation):
        try:
            audio_client = ctypes.c_void_p()
            result_hr = HRESULT()
            get_result = com_method(operation, 3, HRESULT, ctypes.POINTER(HRESULT), ctypes.POINTER(ctypes.c_void_p))
            state["activation_hr"] = int(get_result(operation, ctypes.byref(result_hr), ctypes.byref(audio_client)))
            if state["activation_hr"] >= 0:
                state["activation_hr"] = int(result_hr.value)
                state["audio_client"] = int(audio_client.value or 0)
        except Exception:
            state["activation_hr"] = ctypes.c_long(0x80004005).value  # E_FAIL
        finally:
            event.set()
        return S_OK

    vtable = HandlerVTable(
        ctypes.cast(query_interface, ctypes.c_void_p),
        ctypes.cast(add_ref, ctypes.c_void_p),
        ctypes.cast(release, ctypes.c_void_p),
        ctypes.cast(activate_completed, ctypes.c_void_p),
    )
    handler = Handler(ctypes.pointer(vtable))
    ole32 = ctypes.OleDLL("ole32")
    ole32.CoCreateFreeThreadedMarshaler.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    ole32.CoCreateFreeThreadedMarshaler.restype = HRESULT
    check_hr(
        ole32.CoCreateFreeThreadedMarshaler(
            ctypes.cast(ctypes.pointer(handler), ctypes.c_void_p), ctypes.byref(marshaler_pointer)
        ),
        "CoCreateFreeThreadedMarshaler",
    )
    mmdevapi = ctypes.WinDLL("Mmdevapi.dll", use_last_error=True)
    activate = mmdevapi.ActivateAudioInterfaceAsync
    activate.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(GUID),
        ctypes.POINTER(PropVariantBlob),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    activate.restype = HRESULT
    operation = ctypes.c_void_p()
    hr = activate(
        "VAD\\Process_Loopback",
        ctypes.byref(iid_audio_client),
        ctypes.byref(prop),
        ctypes.cast(ctypes.pointer(handler), ctypes.c_void_p),
        ctypes.byref(operation),
    )
    check_hr(hr, "ActivateAudioInterfaceAsync")

    if not event.wait(15):
        release_com(operation.value)
        raise TimeoutError("Windows no completó la activación de process-loopback en 15 s.")
    release_com(operation.value)
    check_hr(state["activation_hr"], "Activación de process-loopback")
    if not state["audio_client"]:
        release_com(marshaler_pointer.value)
        raise RuntimeError("Windows no devolvió una interfaz de audio.")
    # Keep callback objects and activation storage alive as long as the COM call used them.
    keepalive = (
        handler,
        vtable,
        query_interface,
        add_ref,
        release,
        activate_completed,
        activation_storage,
        prop,
        marshaler_pointer,
    )
    return state["audio_client"], keepalive, (iid_unknown, iid_handler)


def capture_packets(
    audio_client: int,
    seconds: float | None,
    threshold: int,
    stop_event: Event,
    on_audio_block: Callable[[AudioBlock], None] | None = None,
    on_started: Callable[[], None] | None = None,
) -> tuple[int, int, int]:
    iid_capture_client = GUID.parse("C8ADBD64-E71E-48a0-A4DE-185C395CD317")
    format = WaveFormatEx(1, 2, 44100, 44100 * 4, 4, 16, 0)
    format_pointer = ctypes.pointer(format)
    flags = (
        AUDCLNT_STREAMFLAGS_LOOPBACK
        | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM
        | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY
    )
    initialize = com_method(
        audio_client,
        3,
        HRESULT,
        DWORD,
        DWORD,
        REFERENCE_TIME,
        REFERENCE_TIME,
        ctypes.POINTER(WaveFormatEx),
        ctypes.POINTER(GUID),
    )
    check_hr(
        initialize(audio_client, AUDCLNT_SHAREMODE_SHARED, flags, 10_000_000, 0, format_pointer, None),
        "IAudioClient.Initialize",
    )
    get_service = com_method(
        audio_client,
        14,
        HRESULT,
        ctypes.POINTER(GUID),
        ctypes.POINTER(ctypes.c_void_p),
    )
    capture_client = ctypes.c_void_p()
    check_hr(get_service(audio_client, ctypes.byref(iid_capture_client), ctypes.byref(capture_client)), "IAudioClient.GetService")
    start = com_method(audio_client, 10, HRESULT)
    stop = com_method(audio_client, 11, HRESULT)
    get_next_packet_size = com_method(capture_client.value, 5, HRESULT, ctypes.POINTER(UINT32))
    get_buffer = com_method(
        capture_client.value,
        3,
        HRESULT,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(UINT32),
        ctypes.POINTER(DWORD),
        ctypes.POINTER(UINT64),
        ctypes.POINTER(UINT64),
    )
    release_buffer = com_method(capture_client.value, 4, HRESULT, UINT32)

    packet_count = 0
    signal_packet_count = 0
    samples_above_threshold = 0
    try:
        check_hr(start(audio_client), "IAudioClient.Start")
        if on_started is not None:
            on_started()
        deadline = time.monotonic() + seconds if seconds is not None else None
        while not stop_event.is_set() and (deadline is None or time.monotonic() < deadline):
            packet_size = UINT32()
            check_hr(get_next_packet_size(capture_client.value, ctypes.byref(packet_size)), "GetNextPacketSize")
            while packet_size.value:
                data = ctypes.c_void_p()
                frames = UINT32()
                buffer_flags = DWORD()
                device_position = UINT64()
                qpc_position = UINT64()
                check_hr(
                    get_buffer(
                        capture_client.value,
                        ctypes.byref(data),
                        ctypes.byref(frames),
                        ctypes.byref(buffer_flags),
                        ctypes.byref(device_position),
                        ctypes.byref(qpc_position),
                    ),
                    "IAudioCaptureClient.GetBuffer",
                )
                packet_count += 1
                try:
                    count = int(frames.value) * 2
                    silent_packet = bool(buffer_flags.value & AUDCLNT_BUFFERFLAGS_SILENT) or not data.value
                    loud = 0
                    if not silent_packet:
                        samples = ctypes.cast(data, ctypes.POINTER(ctypes.c_int16))
                        for index in range(count):
                            if abs(samples[index]) >= threshold:
                                loud += 1
                        if loud:
                            signal_packet_count += 1
                            samples_above_threshold += loud
                    if on_audio_block is not None:
                        pcm = (
                            bytes(count * ctypes.sizeof(ctypes.c_int16))
                            if silent_packet
                            else ctypes.string_at(data, count * ctypes.sizeof(ctypes.c_int16))
                        )
                        on_audio_block(
                            AudioBlock(
                                time.time(),
                                44100,
                                2,
                                pcm,
                                is_silence=(silent_packet or loud == 0),
                            )
                        )
                finally:
                    check_hr(release_buffer(capture_client.value, frames.value), "IAudioCaptureClient.ReleaseBuffer")
                check_hr(get_next_packet_size(capture_client.value, ctypes.byref(packet_size)), "GetNextPacketSize")
            time.sleep(0.01)
    finally:
        stop(audio_client)
        release_com(capture_client.value)
    return packet_count, signal_packet_count, samples_above_threshold


def count_signal(audio_client: int, seconds: float, threshold: int) -> tuple[int, int, int]:
    return capture_packets(audio_client, seconds, threshold, Event())


class TeamsProcessLoopbackCapture:
    """Captures the Teams process tree; errors are reported without a global-output fallback."""

    def __init__(self, process_id: int | None = None) -> None:
        self.process_id = process_id

    def run(
        self,
        stop_event: Event,
        on_started: Callable[[], None],
        on_audio_block: Callable[[AudioBlock], None],
        on_error: Callable[[str, int | None], None],
    ) -> None:
        if sys.platform != "win32":
            on_error("unsupported_platform", None)
            return

        ole32 = ctypes.OleDLL("ole32")
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, DWORD]
        ole32.CoInitializeEx.restype = HRESULT
        ole32.CoUninitialize.argtypes = []
        ole32.CoUninitialize.restype = None
        com_initialized = False
        audio_client = 0
        keepalive = None
        stage = "initialize_com"
        try:
            hr = ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
            if hr not in (S_OK, 1):  # S_FALSE also initializes the apartment.
                check_hr(hr, "CoInitializeEx")
            com_initialized = True
            stage = "select_teams_process"
            pid = find_teams_root(self.process_id)
            stage = "activate_process_loopback"
            audio_client, keepalive, _ = activate_process_loopback(pid)
            stage = "read_audio"
            capture_packets(
                audio_client,
                seconds=None,
                threshold=1,
                stop_event=stop_event,
                on_audio_block=on_audio_block,
                on_started=on_started,
            )
        except ProcessLoopbackError as error:
            on_error(error.failure_stage, error.failure_code)
        except Exception:
            on_error(stage, None)
        finally:
            try:
                release_com(audio_client)
                if keepalive is not None:
                    release_com(keepalive[-1].value)
            except Exception:
                pass
            if com_initialized:
                ole32.CoUninitialize()


def main() -> int:
    if sys.platform != "win32":
        print("Este comprobador solo funciona en Windows.", file=sys.stderr)
        return 2

    parser = argparse.ArgumentParser(description="Comprueba process-loopback de Teams sin guardar audio.")
    parser.add_argument("--seconds", type=float, default=8.0)
    parser.add_argument("--pid", type=int, help="PID opcional de la instancia raíz de Teams")
    parser.add_argument("--threshold", type=int, default=100, help="Umbral de amplitud PCM (0-32767)")
    args = parser.parse_args()
    if args.seconds <= 0 or not 0 <= args.threshold <= 32767:
        parser.error("--seconds debe ser positivo y --threshold debe estar entre 0 y 32767.")

    pid = find_teams_root(args.pid)
    print(f"Probando process-loopback de Teams (PID {pid}) durante {args.seconds:g} s; sin guardar audio.", flush=True)
    ole32 = ctypes.OleDLL("ole32")
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, DWORD]
    ole32.CoInitializeEx.restype = HRESULT
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None
    hr = ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
    if hr not in (S_OK, 1):  # S_FALSE also initializes the apartment.
        check_hr(hr, "CoInitializeEx")
    try:
        audio_client, keepalive, _ = activate_process_loopback(pid)
        packets, signal_packets, loud_samples = count_signal(audio_client, args.seconds, args.threshold)
        release_com(audio_client)
        release_com(keepalive[-1].value)
        del keepalive
    finally:
        ole32.CoUninitialize()

    detected = signal_packets > 0
    print(f"Paquetes recibidos: {packets}")
    print(f"Paquetes con señal sobre umbral: {signal_packets}")
    print(f"Muestras sobre umbral (solo conteo): {loud_samples}")
    print(f"Audio de Teams detectado: {'sí' if detected else 'no'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
