# Changelog

All notable changes to this project are documented here. The project follows
[Semantic Versioning](https://semver.org/).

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
