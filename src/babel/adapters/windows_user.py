"""Display name of the signed-in Windows user, to label the local microphone.

Sources, in order: the account display name (GetUserNameEx), the Office user name
and, as a last resort, the account e-mail turned into words. Read only, never stored.
"""

from __future__ import annotations

import ctypes
import re
import sys
from ctypes import wintypes

NAME_DISPLAY = 3
NAME_USER_PRINCIPAL = 8


def name_from_email(address: str) -> str | None:
    local, at, _ = address.partition("@")
    if not at or not local:
        return None
    words = [word for word in re.split(r"[._\-+]+", local) if word and not word.isdigit()]
    return " ".join(word.capitalize() for word in words) or None


def _account_name(name_format: int) -> str | None:
    secur32 = ctypes.WinDLL("secur32", use_last_error=True)
    size = wintypes.ULONG(0)
    secur32.GetUserNameExW(name_format, None, ctypes.byref(size))
    if not size.value:
        return None
    buffer = ctypes.create_unicode_buffer(size.value)
    if not secur32.GetUserNameExW(name_format, buffer, ctypes.byref(size)):
        return None
    return buffer.value.strip() or None


def _office_user_name() -> str | None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Office\Common\UserInfo") as key:
            value, _ = winreg.QueryValueEx(key, "UserName")
    except OSError:
        return None
    return str(value).strip() or None


def local_display_name() -> str | None:
    if sys.platform != "win32":
        return None
    for source in (lambda: _account_name(NAME_DISPLAY), _office_user_name):
        try:
            name = source()
        except Exception:
            name = None
        if name:
            return name
    try:
        principal = _account_name(NAME_USER_PRINCIPAL)
    except Exception:
        principal = None
    return name_from_email(principal) if principal else None
