"""Name of the other person in a 1:1 Teams call, read from the call window title.

The user chose this on 2026-10-20. Teams titles a 1:1 call window
"<Name> | <Organization> | <own e-mail> | Microsoft Teams". The format is not a
Microsoft contract, so any title that does not match returns None and Babel keeps
the acoustic labels. Group meetings are not attributed. Only the public Win32
window-title API is used; nothing is read from inside Teams and nothing is stored.
"""

from __future__ import annotations

import ctypes
import re
import time
from collections.abc import Callable, Iterable
from ctypes import wintypes

from babel.adapters.audio.windows.process_loopback import process_snapshot

TEAMS_SUFFIX = "Microsoft Teams"
TEAMS_PROCESS_NAMES = {"ms-teams.exe", "teams.exe"}
# First title segment of Teams' own sections (main window), in Spanish and English.
SECTION_NAMES = {
    "actividad", "activity", "chat", "teams", "equipos", "calendario", "calendar",
    "llamadas", "calls", "archivos", "files", "onedrive", "aplicaciones", "apps",
    "copilot", "comunidades", "communities", "personas", "people", "ayuda", "help",
    "configuración", "settings", "notificaciones", "notifications", "microsoft teams",
}
OWN_NAME_MARKERS = ("(usted)", "(you)", "(tú)")
_TRAILING_TAG = re.compile(r"\s*\((externo|external|invitado|guest)\)\s*$", re.IGNORECASE)


def parse_call_participant(titles: Iterable[str]) -> str | None:
    """Returns the other person's name if exactly one 1:1 call window is present."""
    names: set[str] = set()
    for title in titles:
        segments = [segment.strip() for segment in title.split(" | ")]
        if len(segments) < 4 or segments[-1] != TEAMS_SUFFIX:
            continue
        if not any("@" in segment for segment in segments[1:-1]):
            continue
        candidate = _TRAILING_TAG.sub("", segments[0]).strip()
        lowered = candidate.casefold()
        if (
            not candidate
            or lowered in SECTION_NAMES
            or any(marker in lowered for marker in OWN_NAME_MARKERS)
            or "," in candidate
            or "@" in candidate
        ):
            continue
        names.add(candidate)
    return names.pop() if len(names) == 1 else None


def teams_window_titles() -> list[str]:
    """Titles of the visible top-level windows that belong to Teams processes."""
    teams = {
        pid for pid, (_, name) in process_snapshot().items() if name.casefold() in TEAMS_PROCESS_NAMES
    }
    if not teams:
        return []
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    titles: list[str] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(hwnd, _):
        process_id = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        if process_id.value in teams and user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                titles.append(buffer.value)
        return True

    user32.EnumWindows(collect, 0)
    return titles


class CachedCallParticipant:
    """Callable that returns the current 1:1 call participant, re-reading titles at most every ttl."""

    def __init__(
        self,
        titles: Callable[[], list[str]] = teams_window_titles,
        ttl_seconds: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._titles = titles
        self._ttl = ttl_seconds
        self._clock = clock
        self._expires = float("-inf")
        self._name: str | None = None

    def __call__(self) -> str | None:
        now = self._clock()
        if now >= self._expires:
            try:
                self._name = parse_call_participant(self._titles())
            except Exception:
                self._name = None
            self._expires = now + self._ttl
        return self._name
