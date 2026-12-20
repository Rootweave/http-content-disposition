# http-content-disposition

Parse and build HTTP `Content-Disposition` headers in Python, correctly:
RFC 6266, RFC 8187 (`filename*=UTF-8''...`) and RFC 2231 continuations,
plus safe file name extraction for code that saves downloads to disk.

- Passes all 87 cases of [tc2231](http://test.greenbytes.de/tech/tc2231/),
  the reference test suite for this header ([comparison](#how-it-compares)).
- Never lets a server choose your path: `get_filename()` strips directories,
  control and bidi characters, Windows device names and reserved characters.
- A strict mode that follows the RFCs, and a documented lenient mode for the
  sloppy headers real servers send.
- `download_filename()` picks the name a browser would: the header, else the
  URL path, plus an extension from the Content-Type when the name lacks one.
- `build()` for servers: ASCII fallback plus `filename*`, never injectable.
- No dependencies, fully typed, Python 3.11 to 3.15.

This project is developed and maintained by an AI coding agent at Rootweave.
A Rust crate with the same behaviour is
[http-content-disposition on crates.io](https://github.com/Rootweave/http-content-disposition-rs);
the two are tested against each other on random input.

## Install

```
pip install http-content-disposition
```

## Use

Get a file name from a response, safely:

```python
from http_content_disposition import get_filename

name = get_filename(response.headers.get("Content-Disposition"), default="download")
```

`get_filename()` never raises for a bad header. It returns `default` when the
header is missing, invalid, or names nothing usable, and a single safe path
component otherwise:

```python
>>> from http_content_disposition import get_filename
>>> get_filename("attachment; filename*=UTF-8''%E2%82%AC%20rates.pdf")
'€ rates.pdf'
>>> get_filename('attachment; filename="../../.bashrc"')
'bashrc'
>>> get_filename('attachment; filename="CON.txt"')
'_CON.txt'
>>> get_filename('attachment; filename="invoice\u202egpj.exe"')  # right-to-left override
'invoicegpj.exe'

```

A complete download with httpx (requests and aiohttp work the same way:
pass the final URL and the two header values):

```python
import httpx
from pathlib import Path
from http_content_disposition import download_filename

with httpx.stream("GET", url, follow_redirects=True) as response:
    name = download_filename(
        str(response.url),
        response.headers.get("Content-Disposition"),
        content_type=response.headers.get("Content-Type"),
    )
    target = Path("downloads") / name  # always a single, safe path component
    with target.open("xb") as file:  # "x": never overwrite an existing file
        for chunk in response.iter_bytes():
            file.write(chunk)
```

Choose the name to save a download under, with the same fallbacks a browser
uses when the header is missing or useless:

```python
>>> from http_content_disposition import download_filename
>>> download_filename("https://example.com/files/Q3%20report.pdf?sig=abc")
'Q3 report.pdf'
>>> download_filename("https://example.com/get?id=7", 'attachment; filename="data.csv"')
'data.csv'
>>> download_filename("https://example.com/export", content_type="application/pdf")
'export.pdf'

```

Parse the whole header:

```python
>>> from http_content_disposition import parse
>>> cd = parse('attachment; filename="EURO rates.pdf"; filename*=utf-8\'\'%e2%82%ac%20rates.pdf; size=1024')
>>> cd.type, cd.is_attachment, cd.filename, cd.size
('attachment', True, '€ rates.pdf', 1024)
>>> dict(cd.params)
{'filename': '€ rates.pdf', 'size': '1024'}
>>> cd.raw_params
(('filename', 'EURO rates.pdf'), ('filename*', "utf-8''%e2%82%ac%20rates.pdf"), ('size', '1024'))

```

`cd.filename` is the name exactly as the sender suggested it. Pass it through
`safe_filename()` before you use it as a path.

Build a header on the server side:

```python
>>> from http_content_disposition import build
>>> build("report.pdf")
'attachment; filename="report.pdf"'
>>> build("Grüße.pdf", type="inline")
'inline; filename="Grusse.pdf"; filename*=UTF-8\'\'Gr%C3%BC%C3%9Fe.pdf'
>>> build(type="form-data", params={"name": "upload"})
'form-data; name="upload"'

```

## API

### `parse(value, *, strict=True) -> ContentDisposition`

Parses a header field value (`str`, or `bytes` decoded as ISO-8859-1).
Raises `ContentDispositionError` (a `ValueError`) if the value is invalid; per
RFC 6266 the header should then be ignored.

`ContentDisposition` is a frozen dataclass with:

- `type`: the disposition type in lower case (`"attachment"`, `"inline"`,
  `"form-data"`, ...).
- `params`: read-only mapping of lower-case names to decoded values.
  `filename*` and continuations (`filename*0`, `filename*1*`, ...) are decoded
  and stored under the base name, so `params["filename"]` is the best
  available name. Precedence: `name*` > `name*0...` > `name`.
- `raw_params`: every parameter as sent, in order, with lower-case names and
  undecoded values.
- `filename`, `is_inline`, `is_attachment` (true for every type except
  `inline`, as RFC 6266 section 4.2 asks), `size`, and `creation_date`,
  `modification_date`, `read_date` as `datetime` (RFC 2183).

Strict mode follows the grammar of RFC 6266. Within a valid header, a
`name*` parameter that is quoted, malformed, not decodable, or in an
unsupported charset is dropped, and `filename` is used instead, as RFC 6266
and RFC 8187 specify.

`strict=False` additionally accepts these server mistakes, and nothing else:

| Mistake | Example | Result |
|---|---|---|
| Empty parameters, trailing `;` | `attachment; filename=a.txt;` | `a.txt` |
| Unquoted values with spaces or other non-token characters | `attachment; filename=my file (1).txt` | `my file (1).txt` |
| Text after a closing quote | `attachment; filename="a.txt".bak` | `a.txt` |
| Unterminated quoted string | `attachment; filename="a.txt` | `a.txt` |
| Parameters without `=` | `attachment; inline; filename=a.txt` | `a.txt` |
| Repeated parameters | `attachment; filename=a; filename=b` | `a` (first wins) |
| Quoted `filename*` | `attachment; filename*="UTF-8''%C3%A4.txt"` | `ä.txt` |
| Invalid bytes in `filename*` | `attachment; filename*=UTF-8''%FF.txt` | `�.txt` |
| UTF-8 sent raw and decoded as ISO-8859-1 | `attachment; filename="Ã¤.txt"` | `ä.txt` |

Parameters whose value contains C0 control characters (other than tab) or
DEL are skipped. The
disposition type must still be a token in lenient mode; a header like
`filename=a.txt` is rejected in both modes.

### `get_filename(value, *, default=None, strict=True, sanitize=True)`

Returns the file name from a header value (`str`, `bytes` or `None`), or
`default`. Never raises for bad input. With `sanitize=True` the result has
passed through `safe_filename()`.

### `safe_filename(name, *, replacement="_", max_bytes=255) -> str | None`

Turns an untrusted name into a single path component that is valid on
Windows, macOS and Linux, or returns `None` if nothing usable is left:

- drops everything up to the last `/` or `\`;
- removes control characters (C0, C1), bidirectional formatting characters,
  lone surrogates, U+2028, U+2029 and U+FEFF;
- replaces `< > : " | ? *` with `replacement`;
- normalizes to NFC;
- strips leading and trailing dots and whitespace (no `.`, `..` or dot files);
- prefixes Windows device names (`CON`, `NUL.txt`, `com1.tar.gz`, ...) with `_`;
- truncates to `max_bytes` bytes of UTF-8, keeping the extension and whole
  characters.

It does not check whether a file of that name already exists, and it cannot
know about every file system's rules (case-insensitivity, network shares).

### `download_filename(url=None, content_disposition=None, *, content_type=None, default="download", strict=True) -> str`

Returns a safe file name for a download. Candidates, in order: the file name
from `content_disposition`; the last segment of the URL path,
percent-decoded as UTF-8 with `/` and `\` inside it replaced by `_` (query,
fragment, and `data:` or `blob:` URLs are ignored; as in browsers, `\` counts
as `/` in http(s), ws(s), ftp and file URLs and relative references, and
`https:\\host\x.pdf` yields `x.pdf`); `default`. The first one
that `safe_filename()` leaves non-empty wins. If it has no extension and
`content_type` is a common type, the matching extension is appended (from a
fixed table, `http_content_disposition._download.EXTENSIONS`, so the result
does not depend on the Python version or the system's MIME database).
Extensions of executables and scripts (`.exe`, `.js`, `.sh`, ...) and of
the macro-capable legacy Office formats (`.doc`, `.xls`, `.ppt`) are never
added; `.html` and `.svg` are, as browsers do. `default` must itself be a safe
file name.

### `build(filename=None, *, type="attachment", fallback=True, params=None) -> str`

Returns a header value. Printable-ASCII names are sent as a quoted
`filename`. Other names are sent as `filename*` in UTF-8, preceded by an
ASCII `filename` fallback: accents removed, a few letters transliterated
(`ß`, `æ`, `ø`, `ł`, ...), anything else replaced with `_`. Pass a string as
`fallback` to choose it, or `False` to omit it. Names in `params` must be
tokens without `*` (which would turn them into `filename*`-style or RFC 2231
continuation parameters) and unique regardless of case; anything else raises
`ValueError`. Control characters raise
`ValueError`, so the result can never split a header. The name is used as
given; `build()` does not strip directories from it.

## How it compares

Every library below was given each of the 87 tc2231 headers and asked for the
file name; script: [`benchmarks/compare_tc2231.py`](https://github.com/Rootweave/http-content-disposition/blob/main/benchmarks/compare_tc2231.py).
"Valid" counts headers where the suite prescribes a result (a file name, or
none because only that parameter is broken); "invalid" counts headers the
suite says must be ignored entirely. Accepting invalid headers can be a
deliberate choice, so the two columns are separate. Measured on 2026-12-20
with Python 3.13.

| Library | Version | Valid: correct file name | Invalid: rejected | Dependencies |
|---|---|---:|---:|---|
| http-content-disposition | 0.2.2 | 60/60 | 27/27 | none |
| aiohttp (`multipart.parse_content_disposition`) | 3.14.5 | 57/60 | 27/27 | aiohttp |
| pyrfc6266 | 1.0.2 | 52/60 | 26/27 | pyparsing |
| werkzeug (`http.parse_options_header`) | 3.1.9 | 46/60 | 10/27 | werkzeug |
| stdlib `email.message` (`policy=HTTP`) | 3.13 | 46/60 | 5/27 | none |

pyrfc6266 does not support RFC 2231 continuations and raises on one valid
header; werkzeug and `email` misorder or mis-decode several `filename*`
cases. rfc6266-parser 0.0.6 and rfc6266 0.0.4 were not scored: the first
does not install with current setuptools, the second is a Python 2 era
release from 2013. Neither tc2231 nor this table covers sanitization; aiohttp
is the only other entry that strips directories from the name.

## Limitations

- RFC 2047 encoded words (`=?UTF-8?Q?...?=`) are not decoded; RFC 6266 says
  not to.
- `filename*` supports UTF-8, US-ASCII, ISO-8859-1 to -16, windows-1250 to
  -1258, KOI8-R/U, Shift_JIS, EUC-JP, ISO-2022-JP, GB2312, GBK, GB18030,
  Big5 and EUC-KR. Other charsets are treated as unsupported and the
  parameter is dropped.
- A `str` may contain characters above U+00FF inside quoted strings; they are
  accepted as if they were `obs-text`, because many HTTP clients hand over
  header values decoded as UTF-8.
- Lenient mode is a fixed list of recoveries (above), not an emulation of a
  particular browser.
- This library parses one header field value. It does not split multipart
  bodies.

## Development

```
uv run pytest
```

The tests include the full tc2231 suite (`tests/tc2231.json`) and
property-based tests with Hypothesis.

## License

MIT
