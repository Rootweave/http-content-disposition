"""Turning an untrusted file name into one that is safe to save under."""

from __future__ import annotations

import re
import unicodedata

__all__ = ["safe_filename"]

# Characters that Windows does not allow in file names, plus the path
# separators of all common systems.
_FORBIDDEN = frozenset('<>:"/\\|?*')
# Bidirectional formatting characters can disguise an extension, as in
# "invoice\u202egpj.exe" which displays as "invoiceexe.jpg".
_BIDI = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_RESERVED_RE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9\u00b9\u00b2\u00b3])", re.IGNORECASE)
_STRIP = " .\t\n\r\x0b\x0c\u00a0\u3000"


def safe_filename(name: str, *, replacement: str = "_", max_bytes: int = 255) -> str | None:
    """Return a version of ``name`` that is safe to use as a file name.

    The result is a single path component that is valid on Windows, macOS
    and Linux, or ``None`` if nothing usable is left. Specifically:

    - Any directory part is removed: everything up to the last ``/`` or
      ``\\`` is dropped, so ``"../../etc/passwd"`` becomes ``"passwd"``.
    - Control characters and bidirectional formatting characters are removed.
    - The characters ``< > : " | ? *`` are replaced with ``replacement``.
    - The text is normalized to Unicode NFC.
    - Leading and trailing dots and whitespace are removed, so the result is
      never ``"."``, ``".."`` or a hidden dot file.
    - Windows device names such as ``CON``, ``NUL.txt`` or ``com1.tar.gz``
      get ``"_"`` prepended.
    - The name is shortened to at most ``max_bytes`` bytes of UTF-8, keeping
      the extension where possible.

    ``replacement`` must itself be safe: it may not contain any character
    that this function removes or replaces.
    """
    if not isinstance(name, str):
        raise TypeError(f"expected str, not {type(name).__name__}")
    if any(_is_removed(char) or char in _FORBIDDEN for char in replacement) or replacement.strip(_STRIP) != replacement:
        raise ValueError(f"unsafe replacement {replacement!r}")
    if max_bytes < 1:
        raise ValueError("max_bytes must be positive")
    # Removing characters can join pieces into new forbidden names, so the
    # cheap steps run first and the structural ones after.
    name = re.split(r"[/\\]", name)[-1]
    name = "".join(char for char in name if not _is_removed(char))
    name = "".join(replacement if char in _FORBIDDEN else char for char in name)
    # After the removals: removing a character can bring a base letter and a
    # combining mark together.
    name = unicodedata.normalize("NFC", name)
    name = name.strip(_STRIP)
    if not name:
        return None
    name = _truncate(name, max_bytes).strip(_STRIP)
    if not name:
        return None
    if _RESERVED_RE.fullmatch(name.split(".", 1)[0].rstrip(" ")):
        # Device names are at least three bytes long, so max_bytes >= 3 here.
        name = "_" + _truncate(name, max_bytes - 1).rstrip(_STRIP)
    return name


def _is_removed(char: str) -> bool:
    return char in _BIDI or unicodedata.category(char) in ("Cc", "Cs") or char in "\u2028\u2029\ufeff"


def _truncate(name: str, max_bytes: int) -> str:
    if len(name.encode("utf-8")) <= max_bytes:
        return name
    stem, dot, ext = name.rpartition(".")
    if dot and stem and len(ext.encode("utf-8")) + 1 < max_bytes // 2:
        suffix = "." + ext
        return _cut(stem, max_bytes - len(suffix.encode("utf-8"))).rstrip(_STRIP) + suffix
    return _cut(name, max_bytes)


def _cut(text: str, max_bytes: int) -> str:
    """Cut text to at most max_bytes of UTF-8 without splitting a character
    or a grapheme made of a base character and combining marks."""
    data = text.encode("utf-8")[:max_bytes]
    cut = data.decode("utf-8", "ignore")
    whole = cut
    while whole and len(whole) < len(text) and unicodedata.combining(text[len(whole)]):
        whole = whole[:-1]
    # If backing off to a whole grapheme leaves nothing (a base letter with
    # hundreds of marks), keep the cut at a character boundary instead.
    return whole or cut
