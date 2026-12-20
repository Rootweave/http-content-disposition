"""Building Content-Disposition header field values."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping

__all__ = ["build"]

_TOKEN_RE = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_ATTR_CHARS = frozenset("!#$&+-.^_`|~0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")


def build(
    filename: str | None = None,
    *,
    type: str = "attachment",
    fallback: str | bool = True,
    params: Mapping[str, str] | None = None,
) -> str:
    """Build a Content-Disposition header field value.

    >>> build("report.pdf")
    'attachment; filename="report.pdf"'
    >>> build("Grüße.txt")
    'attachment; filename="Grusse.txt"; filename*=UTF-8\\'\\'Gr%C3%BC%C3%9Fe.txt'

    A file name that is printable ASCII is sent as a quoted ``filename``.
    Any other file name is sent as an RFC 8187 ``filename*`` in UTF-8, which
    all current browsers and HTTP clients understand. With ``fallback=True``
    an ASCII approximation is added as ``filename`` for old clients
    (accents are removed, a few letters such as ``ß`` and ``æ`` are
    transliterated, other characters become ``_``); pass a string to
    choose the fallback yourself, or ``False`` to leave it out.

    ``params`` adds further parameters, such as ``{"name": "field"}`` for
    ``form-data``; non-ASCII values are encoded the same way.

    The file name is used as given: it is not reduced to its last path
    component. The result is pure ASCII. Control characters in any value
    raise :class:`ValueError`, so a header can never be split or injected.
    """
    if not isinstance(type, str) or not _TOKEN_RE.fullmatch(type):
        raise ValueError(f"disposition type must be a token, not {type!r}")
    parts = [type]
    if filename is not None:
        _check_value("filename", filename)
        if _is_printable_ascii(filename):
            parts.append(f"filename={_quote(filename)}")
        else:
            if fallback is True:
                parts.append(f"filename={_quote(_ascii_fallback(filename))}")
            elif fallback is not False:
                if not isinstance(fallback, str) or not _is_printable_ascii(fallback):
                    raise ValueError(f"fallback must be printable ASCII, not {fallback!r}")
                parts.append(f"filename={_quote(fallback)}")
            parts.append(f"filename*={_ext_value(filename)}")
    seen = set()
    for name, value in (params or {}).items():
        # A '*' anywhere would make the name an ext-value or RFC 2231
        # continuation (name*0), which parses as a different parameter.
        if not isinstance(name, str) or not _TOKEN_RE.fullmatch(name) or "*" in name:
            raise ValueError(f"parameter name must be a token without '*', not {name!r}")
        if name.lower() == "filename":
            raise ValueError("pass the file name as the filename argument")
        if name.lower() in seen:
            raise ValueError(f"parameter {name!r} appears more than once (names are case-insensitive)")
        seen.add(name.lower())
        _check_value(name, value)
        if _is_printable_ascii(value):
            parts.append(f"{name}={_quote(value)}")
        else:
            parts.append(f"{name}*={_ext_value(value)}")
    return "; ".join(parts)


def _check_value(name: str, value: object) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a str, not {value.__class__.__name__}")
    for char in value:
        if char < " " or "\x7f" <= char <= "\x9f" or 0xD800 <= ord(char) <= 0xDFFF:
            raise ValueError(f"{name} contains the control character {char!r}")


def _is_printable_ascii(value: str) -> bool:
    return all(" " <= char <= "~" for char in value)


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ext_value(value: str) -> str:
    encoded = "".join(chr(byte) if chr(byte) in _ATTR_CHARS else f"%{byte:02X}" for byte in value.encode("utf-8"))
    return "UTF-8''" + encoded


# Letters that do not decompose into an ASCII base letter under NFKD.
_TRANSLITERATE = {
    "\u00df": "ss",
    "\u1e9e": "SS",
    "\u00e6": "ae",
    "\u00c6": "AE",
    "\u0153": "oe",
    "\u0152": "OE",
    "\u00f8": "o",
    "\u00d8": "O",
    "\u0111": "d",
    "\u0110": "D",
    "\u0142": "l",
    "\u0141": "L",
    "\u00fe": "th",
    "\u00de": "Th",
    "\u00f0": "d",
    "\u00d0": "D",
    "\u0131": "i",
}


def _ascii_fallback(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    out = []
    for char in decomposed:
        if unicodedata.combining(char):
            continue
        char = _TRANSLITERATE.get(char, char)
        out.append(char if _is_printable_ascii(char) else "_")
    return "".join(out)
