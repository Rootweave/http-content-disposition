"""Parse and build HTTP Content-Disposition headers (RFC 6266, RFC 8187).

>>> from http_content_disposition import parse, get_filename, build
>>> parse("attachment; filename*=UTF-8''na%C3%AFve.txt").filename
'naïve.txt'
>>> get_filename('attachment; filename="../../etc/passwd"')
'passwd'
>>> build("naïve.txt")
'attachment; filename="naive.txt"; filename*=UTF-8\\'\\'na%C3%AFve.txt'
"""

from __future__ import annotations

from typing import TypeVar, overload

from ._build import build
from ._download import download_filename
from ._parse import ContentDisposition, ContentDispositionError, parse
from ._sanitize import safe_filename

__all__ = [
    "ContentDisposition",
    "ContentDispositionError",
    "build",
    "download_filename",
    "get_filename",
    "parse",
    "safe_filename",
]

__version__ = "0.2.2"

_T = TypeVar("_T")


@overload
def get_filename(value: str | bytes | None, *, strict: bool = ..., sanitize: bool = ...) -> str | None: ...
@overload
def get_filename(value: str | bytes | None, *, default: _T, strict: bool = ..., sanitize: bool = ...) -> str | _T: ...
def get_filename(
    value: str | bytes | None,
    *,
    default: object = None,
    strict: bool = True,
    sanitize: bool = True,
) -> object:
    """Return the file name from a Content-Disposition header field value.

    This is the usual one-liner for downloaders. It never raises for a bad
    header: if ``value`` is ``None``, invalid, or carries no usable file
    name, ``default`` is returned.

    With ``sanitize=True`` (the default) the name is passed through
    :func:`safe_filename`, so it is a single, harmless path component.
    ``strict`` is passed on to :func:`parse`.
    """
    if value is None:
        return default
    try:
        filename = parse(value, strict=strict).filename
    except ContentDispositionError:
        return default
    if filename is None:
        return default
    if sanitize:
        filename = safe_filename(filename)
        if filename is None:
            return default
    return filename
