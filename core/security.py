"""Credential protection: token encryption at rest, masking and log redaction.

On Windows tokens are encrypted with DPAPI (CryptProtectData), which binds the
ciphertext to the current Windows user account. On other platforms the token is
stored base64-encoded in a file only the owner can read (best effort).
"""
from __future__ import annotations

import base64
import re
import sys

TOKEN_PATTERNS = [
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)(authorization:\s*(?:bearer|token)\s+)[^\s'\"]+"),
    re.compile(r"(?i)\b((?:bearer|token)\s+)[A-Za-z0-9_\-.]{20,}"),
]

KNOWN_PREFIXES = ("ghp_", "github_pat_", "gho_", "ghu_", "ghs_", "ghr_")


def mask_token(token: str | None) -> str:
    """Return a display-safe version of a token. Never reveals more than 8 chars."""
    if not token:
        return "—"
    if len(token) <= 12:
        return "*" * len(token)
    return f"{token[:4]}{'*' * 10}{token[-4:]}"


def redact(text: str) -> str:
    """Strip anything that looks like a GitHub credential from free text."""
    if not text:
        return text
    out = text
    for pattern in TOKEN_PATTERNS:
        if pattern.groups:
            out = pattern.sub(lambda m: m.group(1) + "[REDACTED]", out)
        else:
            out = pattern.sub("[REDACTED]", out)
    return out


def token_kind(token: str) -> str:
    if token.startswith("github_pat_"):
        return "Fine-grained PAT"
    if token.startswith("ghp_"):
        return "Classic PAT"
    if token.startswith("gho_"):
        return "OAuth token"
    if token.startswith(("ghu_", "ghs_")):
        return "GitHub App token"
    return "Unknown format"


# --------------------------------------------------------------------- DPAPI
if sys.platform == "win32":  # pragma: no cover - exercised on Windows only
    import ctypes
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob), wintypes.LPCWSTR, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
    _ENTROPY = b"ASSYAREF.DEV::GITHUB-RECON"
    _UI_FORBIDDEN = 0x01

    def _blob(data: bytes):
        buf = ctypes.create_string_buffer(data, len(data))
        return _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    def _dpapi(data: bytes, protect: bool) -> bytes:
        blob_in, _keep = _blob(data)
        entropy, _keep2 = _blob(_ENTROPY)
        blob_out = _DataBlob()
        if protect:
            ok = _crypt32.CryptProtectData(ctypes.byref(blob_in), "github-recon", ctypes.byref(entropy),
                                           None, None, _UI_FORBIDDEN, ctypes.byref(blob_out))
        else:
            ok = _crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, ctypes.byref(entropy),
                                             None, None, _UI_FORBIDDEN, ctypes.byref(blob_out))
        if not ok:
            raise OSError("DPAPI operation failed (token belongs to another Windows user?)")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))

    STORAGE_BACKEND = "Windows DPAPI"
else:
    _dpapi = None
    STORAGE_BACKEND = "base64 (owner-only file permissions)"


def encrypt_token(token: str) -> str:
    raw = token.encode("utf-8")
    if _dpapi is not None:
        return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode("ascii")
    return "b64:" + base64.b64encode(raw).decode("ascii")


def decrypt_token(stored: str) -> str:
    scheme, _, payload = stored.partition(":")
    data = base64.b64decode(payload)
    if scheme == "dpapi":
        if _dpapi is None:
            raise OSError("Token was encrypted with Windows DPAPI and cannot be read on this OS.")
        return _dpapi(data, False).decode("utf-8")
    if scheme == "b64":
        return data.decode("utf-8")
    raise ValueError("Unknown token storage scheme")
