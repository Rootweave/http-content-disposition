"""Parsing of Content-Disposition header field values.

Implements the grammar of RFC 6266 section 4.1, the ext-value encoding of
RFC 8187 (which obsoletes RFC 5987) and the parameter continuations of
RFC 2231 section 3.
"""

from __future__ import annotations

import codecs
import datetime
import email.utils
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import NamedTuple

__all__ = ["ContentDisposition", "ContentDispositionError", "parse"]


class ContentDispositionError(ValueError):
    """Raised when a header field value cannot be parsed.

    RFC 6266 asks recipients to ignore a Content-Disposition header field
    whose value is invalid, as if it had not been sent at all.
    """


# RFC 9110 section 5.6.2: tchar
_TOKEN_RE = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_OWS_RE = re.compile(r"[ \t]*")
# RFC 8187 section 3.2.1: ext-value = charset "'" [ language ] "'" value-chars
_EXT_VALUE_RE = re.compile(
    r"(?P<charset>[A-Za-z0-9!#$%&+\-^_`{}~]+)"
    r"'(?P<language>[A-Za-z0-9\-]*)'"
    r"(?P<chars>(?:%[0-9A-Fa-f]{2}|[A-Za-z0-9!#$&+\-.^_`|~])*)"
)
# The value-chars of a continuation segment other than the first.
_EXT_CHARS_RE = re.compile(r"(?:%[0-9A-Fa-f]{2}|[A-Za-z0-9!#$&+\-.^_`|~])*")
# RFC 2231 section 3: name*N or name*N* where N has no leading zeros.
_CONTINUATION_RE = re.compile(r"(?P<name>.+?)\*(?P<index>0|[1-9][0-9]{0,8})(?P<ext>\*)?")

# Character sets that ext-values may use. RFC 8187 requires UTF-8 and allows
# ISO-8859-1. The others are common legacy charsets. Codecs that are not plain
# character sets (utf-7, idna, unicode_escape, ...) are deliberately absent.
_CHARSETS = frozenset(
    codecs.lookup(name).name
    for name in (
        "utf-8",
        "us-ascii",
        *(f"iso-8859-{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 14, 15, 16)),
        *(f"windows-{n}" for n in range(1250, 1259)),
        "koi8-r",
        "koi8-u",
        "shift_jis",
        "euc-jp",
        "iso-2022-jp",
        "gb2312",
        "gbk",
        "gb18030",
        "big5",
        "euc-kr",
    )
)


class _Param(NamedTuple):
    name: str
    value: str
    quoted: bool


def _lookup_charset(name: str) -> str | None:
    try:
        canonical = codecs.lookup(name).name
    except LookupError:
        return None
    return canonical if canonical in _CHARSETS else None


@dataclass(frozen=True, repr=False)
class ContentDisposition:
    """A parsed Content-Disposition header field value.

    ``type`` is the disposition type in lower case, for example
    ``"attachment"``, ``"inline"`` or ``"form-data"``.

    ``params`` maps lower-case parameter names to their decoded values.
    Encoded parameters (``filename*``) and RFC 2231 continuations
    (``filename*0``, ``filename*1``, ...) are decoded and stored under the
    base name, taking precedence over the plain parameter, so
    ``params["filename"]`` is the best available file name.

    ``raw_params`` lists every parameter as it appeared in the header, in
    order, with lower-case names and undecoded values (quoted strings are
    unquoted).
    """

    type: str
    params: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}), hash=False)
    raw_params: tuple[tuple[str, str], ...] = ()

    def __repr__(self) -> str:
        return f"ContentDisposition(type={self.type!r}, params={dict(self.params)!r})"

    @property
    def filename(self) -> str | None:
        """The file name the sender suggested, unsanitized.

        This value comes from the network: it may contain path separators,
        control characters or names that are dangerous on some file systems.
        Pass it through :func:`safe_filename` before using it as a path.
        """
        return self.params.get("filename")

    @property
    def is_inline(self) -> bool:
        """True for the disposition type ``inline``."""
        return self.type == "inline"

    @property
    def is_attachment(self) -> bool:
        """True unless the disposition type is ``inline``.

        RFC 6266 section 4.2 tells recipients to handle unknown disposition
        types like ``attachment``.
        """
        return self.type != "inline"

    @property
    def creation_date(self) -> datetime.datetime | None:
        """The ``creation-date`` parameter (RFC 2183), if present and valid."""
        return _date(self.params.get("creation-date"))

    @property
    def modification_date(self) -> datetime.datetime | None:
        """The ``modification-date`` parameter (RFC 2183), if present and valid."""
        return _date(self.params.get("modification-date"))

    @property
    def read_date(self) -> datetime.datetime | None:
        """The ``read-date`` parameter (RFC 2183), if present and valid."""
        return _date(self.params.get("read-date"))

    @property
    def size(self) -> int | None:
        """The ``size`` parameter (RFC 2183) in bytes, if present and valid."""
        value = self.params.get("size")
        # More than 30 digits is no file size (and int() refuses > 4300 digits).
        if value is None or not value.isascii() or not value.isdigit() or len(value) > 30:
            return None
        return int(value)


def _date(value: str | None) -> datetime.datetime | None:
    if value is None:
        return None
    try:
        return email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def parse(value: str | bytes, *, strict: bool = True) -> ContentDisposition:
    """Parse a Content-Disposition header field value.

    ``value`` is the field value without the field name, for example
    ``'attachment; filename="report.pdf"'``. Bytes are decoded as ISO-8859-1,
    as HTTP prescribes.

    In strict mode (the default) the value must match the grammar of
    RFC 6266; otherwise :class:`ContentDispositionError` is raised, and the
    header field should be ignored. Individual ``name*`` parameters whose
    encoding is invalid or uses an unsupported charset are dropped, as
    RFC 6266 and RFC 8187 ask.

    With ``strict=False`` the parser also accepts common server mistakes:
    empty parameters and trailing semicolons, unquoted values containing
    spaces or other non-token characters, unterminated quoted strings, text
    after a closing quote, parameters without a value, repeated parameters
    (the first one wins), quoted ``name*`` values, invalid bytes in encoded
    values (replaced with U+FFFD) and UTF-8 file names that were decoded as
    ISO-8859-1 (``"Ã¤"`` becomes ``"ä"``). The disposition type itself must
    still be a token.
    """
    if isinstance(value, (bytes, bytearray)):
        text = bytes(value).decode("iso-8859-1")
    elif isinstance(value, str):
        text = value
    else:
        raise TypeError(f"expected str or bytes, not {type(value).__name__}")
    parser = _Parser(text, strict)
    disposition_type, raw = parser.run()
    params = _resolve(raw, strict)
    return ContentDisposition(
        type=disposition_type.lower(),
        params=MappingProxyType(params),
        raw_params=tuple((param.name, param.value) for param in raw),
    )


class _Parser:
    def __init__(self, text: str, strict: bool) -> None:
        self.text = text
        self.pos = 0
        self.strict = strict

    def error(self, message: str) -> ContentDispositionError:
        return ContentDispositionError(f"{message} at position {self.pos} in {self.text!r}")

    def skip_ows(self) -> None:
        self.pos = _OWS_RE.match(self.text, self.pos).end()  # type: ignore[union-attr]

    def at_end(self) -> bool:
        return self.pos >= len(self.text)

    def peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def token(self) -> str | None:
        match = _TOKEN_RE.match(self.text, self.pos)
        if match is None:
            return None
        self.pos = match.end()
        return match.group()

    def run(self) -> tuple[str, list[_Param]]:
        self.skip_ows()
        disposition_type = self.token()
        if disposition_type is None:
            raise self.error("expected a disposition type")
        self.skip_ows()
        if not self.at_end() and self.peek() != ";":
            raise self.error("expected ';'")
        params: list[_Param] = []
        seen: set[str] = set()
        while not self.at_end():
            # self.peek() == ";"
            self.pos += 1
            self.skip_ows()
            param = self.strict_param() if self.strict else self.lenient_param()
            if param is None:
                continue
            if param.name in seen:
                if self.strict:
                    raise ContentDispositionError(f"parameter {param.name!r} appears more than once in {self.text!r}")
                continue
            seen.add(param.name)
            params.append(param)
        return disposition_type, params

    def strict_param(self) -> _Param | None:
        name = self.token()
        if name is None:
            raise self.error("expected a parameter name")
        self.skip_ows()
        drop = False
        if self.peek() == "*" and not name.endswith("*"):
            # "filename *=": whitespace inside the parameter name. The
            # parameter is invalid and dropped, the rest of the header stays.
            self.pos += 1
            self.skip_ows()
            drop = True
        if self.peek() != "=":
            raise self.error("expected '='")
        self.pos += 1
        self.skip_ows()
        quoted = self.peek() == '"'
        if quoted:
            value = self.quoted_string()
        else:
            token = self.token()
            if token is None:
                raise self.error("expected a token or quoted string")
            value = token
        self.skip_ows()
        if not self.at_end() and self.peek() != ";":
            raise self.error("expected ';'")
        if drop:
            return None
        return _Param(name.lower(), value, quoted)

    def quoted_string(self) -> str:
        # RFC 9110 section 5.6.4. Characters above U+00FF are accepted like
        # obs-text, because callers often pass values already decoded from
        # UTF-8.
        start = self.pos
        self.pos += 1
        out: list[str] = []
        text = self.text
        while self.pos < len(text):
            char = text[self.pos]
            if char == '"':
                self.pos += 1
                return "".join(out)
            if char == "\\":
                if self.pos + 1 >= len(text):
                    break
                char = text[self.pos + 1]
                if not _is_qtext_char(char) and char not in '"\\':
                    self.pos += 1
                    raise self.error("invalid character in quoted-pair")
                out.append(char)
                self.pos += 2
                continue
            if not _is_qtext_char(char):
                raise self.error("invalid character in quoted string")
            out.append(char)
            self.pos += 1
        self.pos = start
        raise self.error("unterminated quoted string")

    def lenient_param(self) -> _Param | None:
        text = self.text
        end = text.find(";", self.pos)
        if end == -1:
            end = len(text)
        name = self.token()
        self.skip_ows()
        if name is None or self.peek() != "=":
            # Not a parameter: skip to the next ';'.
            self.pos = end
            return None
        self.pos += 1
        self.skip_ows()
        quoted = self.peek() == '"'
        if quoted:
            value = self.lenient_quoted_string()
            # Skip anything between the closing quote and the next ';'.
            next_semicolon = text.find(";", self.pos)
            self.pos = len(text) if next_semicolon == -1 else next_semicolon
        else:
            value = text[self.pos : end].strip(" \t")
            self.pos = end
        if any(_is_control(char) for char in value):
            return None
        return _Param(name.lower(), value, quoted)

    def lenient_quoted_string(self) -> str:
        self.pos += 1
        out: list[str] = []
        text = self.text
        while self.pos < len(text):
            char = text[self.pos]
            if char == '"':
                self.pos += 1
                return "".join(out)
            if char == "\\" and self.pos + 1 < len(text):
                out.append(text[self.pos + 1])
                self.pos += 2
                continue
            out.append(char)
            self.pos += 1
        return "".join(out)


def _is_qtext_char(char: str) -> bool:
    # qdtext and the characters allowed in quoted-pair, minus '"' and '\'
    return char == "\t" or (" " <= char <= "~" and char not in '"\\') or char >= "\x80"


def _is_control(char: str) -> bool:
    return char < " " and char != "\t" or char == "\x7f"


def _decode_ext_value(value: str, quoted: bool, strict: bool) -> str | None:
    """Decode an RFC 8187 ext-value, or return None if it is invalid.

    RFC 8187 ext-values are never quoted; strict mode drops quoted ones.
    """
    if quoted and strict:
        return None
    match = _EXT_VALUE_RE.fullmatch(value)
    if match is None:
        return None
    charset = _lookup_charset(match.group("charset"))
    if charset is None:
        return None
    return _decode_pct(match.group("chars"), charset, strict)


def _decode_pct(chars: str, charset: str, strict: bool) -> str | None:
    data = _unquote_to_bytes(chars)
    try:
        return data.decode(charset, "strict" if strict else "replace")
    except UnicodeDecodeError:
        return None


def _unquote_to_bytes(chars: str) -> bytes:
    # chars only contains attr-chars (ASCII) and valid %XX sequences.
    out = bytearray()
    i = 0
    while i < len(chars):
        if chars[i] == "%":
            out.append(int(chars[i + 1 : i + 3], 16))
            i += 3
        else:
            out.append(ord(chars[i]))
            i += 1
    return bytes(out)


def _resolve(raw: list[_Param], strict: bool) -> dict[str, str]:
    """Combine plain, encoded and continued parameters into decoded values."""
    plain: dict[str, str] = {}
    extended: dict[str, str] = {}
    segments: dict[str, dict[int, _Param]] = {}
    broken: set[str] = set()
    for param in raw:
        name, value = param.name, param.value
        cont = _CONTINUATION_RE.fullmatch(name)
        if cont is not None:
            base = cont.group("name")
            index = int(cont.group("index"))
            parts = segments.setdefault(base, {})
            if index in parts:
                # name*0 and name*0* both present: ambiguous.
                broken.add(base)
            # Mark encoded segments by keeping the trailing "*" in the name.
            parts[index] = param._replace(name="*" if cont.group("ext") else "")
            continue
        if name.endswith("*") and len(name) > 1:
            decoded = _decode_ext_value(value, param.quoted, strict)
            if decoded is not None:
                extended[name[:-1]] = decoded
            continue
        plain[name] = _recover_utf8(value) if not strict else value
    continued: dict[str, str] = {}
    for base, parts in segments.items():
        if base in broken:
            continue
        decoded = _join_continuation(parts, strict)
        if decoded is not None:
            continued[base] = decoded
    result = plain
    result.update(continued)
    result.update(extended)
    return result


def _join_continuation(parts: dict[int, _Param], strict: bool) -> str | None:
    """Join RFC 2231 continuation segments, starting at 0 and stopping at a gap.

    In ``parts`` the name of a segment is "*" if it is encoded, else "".
    """
    if 0 not in parts:
        return None
    ordered: list[_Param] = []
    index = 0
    while index in parts:
        ordered.append(parts[index])
        index += 1
    first = ordered[0]
    if not first.name:
        if any(part.name for part in ordered):
            return None
        joined = "".join(part.value for part in ordered)
        return joined if strict else _recover_utf8(joined)
    if strict and any(part.quoted and part.name for part in ordered):
        return None
    match = _EXT_VALUE_RE.fullmatch(first.value)
    if match is None:
        return None
    charset = _lookup_charset(match.group("charset"))
    if charset is None:
        return None
    data = bytearray(_unquote_to_bytes(match.group("chars")))
    for part in ordered[1:]:
        value = part.value
        if part.name:
            if _EXT_CHARS_RE.fullmatch(value) is None:
                return None
            data += _unquote_to_bytes(value)
        else:
            try:
                data += value.encode(charset)
            except UnicodeEncodeError:
                return None
    try:
        return bytes(data).decode(charset, "strict" if strict else "replace")
    except UnicodeDecodeError:
        return None


def _recover_utf8(value: str) -> str:
    """Undo UTF-8 text that was decoded as ISO-8859-1 ("Ã¤" -> "ä")."""
    if value.isascii():
        return value
    try:
        return value.encode("iso-8859-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value
