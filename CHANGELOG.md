# Changelog

All notable changes to this project are documented here. The project follows
[Semantic Versioning](https://semver.org/).

## 0.2.2 - 2026-12-20

- `download_filename()` now reads URLs the way browsers do (WHATWG URL
  Standard) where it matters for the file name: `\` counts as `/` in http(s),
  ws(s), ftp and file URLs and in relative references, slashes after
  `https:` precede the host, and tabs and newlines are removed. Before,
  `https:\\evil.com\x.pdf` gave `__evil.com_x.pdf` instead of `x.pdf`.
- Documented precisely which control characters make lenient parsing skip
  a parameter (C0 other than tab, and DEL).

## 0.2.1 - 2026-12-20

Fixes from an independent review:

- `ContentDisposition.size` returned an error instead of `None` for a value
  of more than 4300 digits; values over 30 digits are now `None`.
- `build()` accepted parameter names containing `*` (such as `name*0`),
  which parse back as continuations that override another parameter, and
  names differing only in case, which strict parsing rejects. Both now raise
  `ValueError`.
- `safe_filename()` normalized to NFC before removing invisible characters,
  so its result could be unnormalized; it now normalizes afterwards.
- `safe_filename()` could drop the whole stem when shortening a letter
  followed by hundreds of combining marks; it now keeps a cut at a character
  boundary in that case.
- `download_filename()` no longer appends `.doc`, `.xls` or `.ppt` (formats
  that carry macros); the documentation now says precisely which types are
  left out.

## 0.2.0 - 2026-12-20

- `download_filename()`: choose a safe file name for a download from the
  Content-Disposition header, the URL path and the Content-Type, with a fixed
  table of extensions that never includes executables or scripts.

## 0.1.0 - 2026-12-20

First release.

- `parse()`: strict RFC 6266 parsing with RFC 8187 `filename*` decoding and
  RFC 2231 continuations; `strict=False` for common server mistakes.
- `get_filename()`: never-raising file name extraction, sanitized by default.
- `safe_filename()`: reduce an untrusted name to one safe path component.
- `build()`: build header values with an ASCII fallback and `filename*`.
- Passes all 87 cases of the tc2231 test suite.
