"""Choosing the file name for a download, as browsers and download tools do."""

from __future__ import annotations

import re
import urllib.parse

from ._parse import ContentDispositionError, parse
from ._sanitize import safe_filename

__all__ = ["download_filename"]

# Extensions for common media types. A fixed table rather than the mimetypes
# module, whose answers differ between Python versions and systems. Types the
# operating system runs as programs (executables, scripts, installers) and the
# legacy Office formats that carry macros (.doc, .xls, .ppt) are left out on
# purpose: a server must not be able to turn "report" into "report.exe" or
# "report.js". Documents that may contain script when opened in a browser
# (.html, .svg) are included, as browsers name downloads the same way.
EXTENSIONS: dict[str, str] = {
    "application/pdf": ".pdf",
    "application/zip": ".zip",
    "application/gzip": ".gz",
    "application/x-gzip": ".gz",
    "application/x-tar": ".tar",
    "application/x-bzip2": ".bz2",
    "application/x-xz": ".xz",
    "application/zstd": ".zst",
    "application/x-7z-compressed": ".7z",
    "application/vnd.rar": ".rar",
    "application/json": ".json",
    "application/ld+json": ".jsonld",
    "application/geo+json": ".geojson",
    "application/xml": ".xml",
    "application/yaml": ".yaml",
    "application/toml": ".toml",
    "application/sql": ".sql",
    "application/rtf": ".rtf",
    "application/epub+zip": ".epub",
    "application/wasm": ".wasm",
    "application/vnd.apache.parquet": ".parquet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/vnd.oasis.opendocument.text": ".odt",
    "application/vnd.oasis.opendocument.spreadsheet": ".ods",
    "application/vnd.oasis.opendocument.presentation": ".odp",
    "text/plain": ".txt",
    "text/html": ".html",
    "text/css": ".css",
    "text/csv": ".csv",
    "text/tab-separated-values": ".tsv",
    "text/markdown": ".md",
    "text/xml": ".xml",
    "text/calendar": ".ics",
    "text/vcard": ".vcf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/avif": ".avif",
    "image/svg+xml": ".svg",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
    "image/heic": ".heic",
    "image/vnd.microsoft.icon": ".ico",
    "image/x-icon": ".ico",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/aac": ".aac",
    "audio/ogg": ".ogg",
    "audio/opus": ".opus",
    "audio/flac": ".flac",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/webm": ".weba",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/ogg": ".ogv",
    "video/quicktime": ".mov",
    "video/x-matroska": ".mkv",
    "video/x-msvideo": ".avi",
    "font/woff": ".woff",
    "font/woff2": ".woff2",
    "font/ttf": ".ttf",
    "font/otf": ".otf",
}

_EXTENSION_RE = re.compile(r"\.[A-Za-z0-9]{1,10}")
# URL schemes whose "path" is not a file name.
_NO_PATH_SCHEMES = frozenset({"data", "blob", "javascript", "about", "mailto"})
# WHATWG URL "special" schemes other than file: "\" counts as "/", and any
# run of slashes after "scheme:" is followed by the host.
_SPECIAL_SCHEMES = frozenset({"http", "https", "ftp", "ws", "wss"})
_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:")
_C0_AND_SPACE = "".join(chr(code) for code in range(0x21))


def download_filename(
    url: str | None = None,
    content_disposition: str | bytes | None = None,
    *,
    content_type: str | bytes | None = None,
    default: str = "download",
    strict: bool = True,
) -> str:
    """Choose a safe file name for a download, the way browsers do.

    >>> download_filename("https://example.com/files/Q3%20report.pdf?sig=abc")
    'Q3 report.pdf'
    >>> download_filename("https://example.com/get?id=7", 'attachment; filename="data.csv"')
    'data.csv'
    >>> download_filename("https://example.com/export", content_type="application/pdf")
    'export.pdf'
    >>> download_filename("https://example.com/", default="index.html")
    'index.html'

    The candidates, in order:

    1. the file name in ``content_disposition`` (parsed with ``strict``);
    2. the last segment of the URL path, percent-decoded as UTF-8 (``/`` and
       ``\\`` inside it become ``_``); the query and fragment are ignored,
       and so are ``data:``, ``blob:`` and similar URLs. As in browsers
       (WHATWG URL Standard), ``\\`` counts as ``/`` in http(s), ws(s), ftp
       and file URLs and in relative references, any slashes after
       ``https:`` precede the host, and tabs and newlines are removed;
    3. ``default``.

    The first candidate that :func:`safe_filename` leaves non-empty wins and
    is returned sanitized. If it has no extension and ``content_type`` is one
    of the common types in ``EXTENSIONS``, that extension is appended.
    Extensions for executables, scripts and macro-capable legacy Office
    formats are never added.

    ``default`` must survive :func:`safe_filename` unchanged; otherwise
    :class:`ValueError` is raised.
    """
    if safe_filename(default) != default:
        raise ValueError(f"default must be a safe file name, not {default!r}")
    name = None
    if content_disposition is not None:
        try:
            candidate = parse(content_disposition, strict=strict).filename
        except ContentDispositionError:
            candidate = None
        if candidate is not None:
            name = safe_filename(candidate)
    if name is None and url:
        name = _name_from_url(url)
    if name is None:
        name = default
    return _add_extension(name, content_type)


def _name_from_url(url: str) -> str | None:
    """The last path segment of a URL, following the WHATWG URL Standard where
    it matters for that segment."""
    url = url.strip(_C0_AND_SPACE).replace("\t", "").replace("\n", "").replace("\r", "")
    url = re.split(r"[?#]", url, maxsplit=1)[0]
    scheme_match = _SCHEME_RE.match(url)
    if scheme_match is None:
        # A relative reference; browsers resolve it against an http(s) page.
        path = _after_authority(url.replace("\\", "/"))
    else:
        scheme = scheme_match.group()[:-1].lower()
        rest = url[scheme_match.end() :]
        if scheme in _NO_PATH_SCHEMES:
            return None
        if scheme in _SPECIAL_SCHEMES:
            rest = rest.replace("\\", "/").lstrip("/")
            slash = rest.find("/")
            path = "" if slash == -1 else rest[slash:]
        elif scheme == "file":
            path = _after_authority(rest.replace("\\", "/"))
        else:
            path = _after_authority(rest)
    segment = path.rsplit("/", 1)[-1]
    if not segment:
        return None
    decoded = urllib.parse.unquote(segment, encoding="utf-8", errors="replace")
    return safe_filename(decoded.replace("/", "_").replace("\\", "_"))


def _after_authority(reference: str) -> str:
    """Drop a leading "//authority" from a reference."""
    if not reference.startswith("//"):
        return reference
    slash = reference.find("/", 2)
    return "" if slash == -1 else reference[slash:]


def _add_extension(name: str, content_type: str | bytes | None) -> str:
    if content_type is None:
        return name
    if isinstance(content_type, (bytes, bytearray)):
        content_type = bytes(content_type).decode("iso-8859-1")
    media_type = content_type.split(";", 1)[0].strip().lower()
    extension = EXTENSIONS.get(media_type)
    if extension is None:
        return name
    stem, dot, suffix = name.rpartition(".")
    if dot and stem and _EXTENSION_RE.fullmatch("." + suffix):
        return name
    return safe_filename(name + extension) or name
