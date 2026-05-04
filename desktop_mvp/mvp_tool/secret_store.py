from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes


class SecretStoreError(RuntimeError):
    pass


class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


class SecretStore:
    def __init__(self, description: str = "Timed Nightly Login Credential") -> None:
        self.description = description
        self._crypt32 = ctypes.windll.crypt32
        self._kernel32 = ctypes.windll.kernel32

    def protect(self, plaintext: str) -> str:
        raw = plaintext.encode("utf-8")
        in_blob = self._bytes_to_blob(raw)
        out_blob = DATA_BLOB()
        if not self._crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            self.description,
            None,
            None,
            None,
            0,
            ctypes.byref(out_blob),
        ):
            raise SecretStoreError(ctypes.WinError())
        try:
            protected = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return base64.b64encode(protected).decode("ascii")
        finally:
            self._kernel32.LocalFree(out_blob.pbData)

    def unprotect(self, protected_text: str) -> str:
        raw = base64.b64decode(protected_text.encode("ascii"))
        in_blob = self._bytes_to_blob(raw)
        out_blob = DATA_BLOB()
        if not self._crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(out_blob),
        ):
            raise SecretStoreError(ctypes.WinError())
        try:
            plaintext = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return plaintext.decode("utf-8")
        finally:
            self._kernel32.LocalFree(out_blob.pbData)

    @staticmethod
    def _bytes_to_blob(data: bytes) -> DATA_BLOB:
        blob = DATA_BLOB()
        buffer = ctypes.create_string_buffer(data, len(data))
        blob.cbData = len(data)
        blob.pbData = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))
        blob._buffer = buffer  # type: ignore[attr-defined]
        return blob
