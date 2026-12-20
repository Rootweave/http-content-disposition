"""Property-based tests: invariants that must hold for every input."""

from __future__ import annotations

import string
import unicodedata

from hypothesis import given, settings
from hypothesis import strategies as st

from http_content_disposition import (
    ContentDispositionError,
    build,
    download_filename,
    get_filename,
    parse,
    safe_filename,
)

# Text with the characters that matter to the grammar, so that the parser is
# exercised beyond its first error.
GRAMMAR = st.text(
    alphabet=st.sampled_from(
        ["a", "Z", "0", "9", "*", "'", '"', "\\", ";", "=", "%", " ", "\t", ",", ".", "-", "_", "/"]
    )
    | st.sampled_from(["\u00e4", "\u20ac", "\x00", "\n"])
)
ANY_TEXT = st.one_of(GRAMMAR, st.text())
PARAM_NAMES = st.sampled_from(["filename", "filename*", "filename*0", "filename*0*", "filename*1", "filename*1*", "x"])


@st.composite
def headers(draw: st.DrawFn) -> str:
    """Mostly well-formed headers built from parts, with random noise."""
    parts = [draw(st.sampled_from(["attachment", "inline", "form-data", "ATTACHMENT"]))]
    for _ in range(draw(st.integers(0, 4))):
        name = draw(PARAM_NAMES)
        value = draw(
            st.one_of(
                st.text(alphabet=string.ascii_letters + string.digits + "!#$&+-.^_`|~%", min_size=1),
                st.builds(lambda v: '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"', st.text()),
                st.builds(lambda v: "UTF-8''" + v, st.text(alphabet=string.ascii_letters + "%0123456789AF")),
            )
        )
        parts.append(f"{name}={value}")
    return draw(st.sampled_from(["; ", ";", " ; "])).join(parts)


@settings(max_examples=2000)
@given(st.one_of(ANY_TEXT, headers()), st.booleans())
def test_parse_only_raises_its_own_error(value: str, strict: bool) -> None:
    try:
        result = parse(value, strict=strict)
    except ContentDispositionError:
        return
    assert result.type == result.type.lower()
    assert all(name == name.lower() for name in result.params)
    for name, param_value in result.params.items():
        assert isinstance(param_value, str)
        assert not name.endswith("*") or "*" in name[:-1] or name in dict(result.raw_params)


@settings(max_examples=1000)
@given(st.binary(), st.booleans())
def test_parse_bytes(value: bytes, strict: bool) -> None:
    try:
        parse(value, strict=strict)
    except ContentDispositionError:
        pass


@settings(max_examples=1000)
@given(st.one_of(ANY_TEXT, headers()))
def test_strict_valid_is_lenient_valid(value: str) -> None:
    try:
        strict = parse(value)
    except ContentDispositionError:
        return
    lenient = parse(value, strict=False)
    assert lenient.type == strict.type
    assert [name for name, _ in lenient.raw_params] == [name for name, _ in strict.raw_params]


@settings(max_examples=1000)
@given(st.one_of(ANY_TEXT, headers()), st.booleans())
def test_get_filename_is_safe(value: str, strict: bool) -> None:
    result = get_filename(value, strict=strict)
    assert result is None or safe_filename(result) == result


def no_controls(text: str) -> bool:
    return not any(c < " " or "\x7f" <= c <= "\x9f" or 0xD800 <= ord(c) <= 0xDFFF for c in text)


VALID_NAMES = st.text().filter(no_controls)


@settings(max_examples=2000)
@given(VALID_NAMES, st.sampled_from([True, False, "fallback.bin"]), st.booleans())
def test_build_round_trips(name: str, fallback: bool | str, strict: bool) -> None:
    header = build(name, fallback=fallback)
    assert header.isascii()
    assert "\r" not in header and "\n" not in header
    assert parse(header, strict=strict).filename == name


@settings(max_examples=500)
@given(st.dictionaries(st.from_regex(r"[a-z][a-z0-9-]{0,8}", fullmatch=True), VALID_NAMES, max_size=4))
def test_build_params_round_trip(params: dict[str, str]) -> None:
    params = {k: v for k, v in params.items() if k != "filename"}
    result = parse(build("f", type="form-data", params=params))
    assert dict(result.params) == {"filename": "f", **params}


@settings(max_examples=3000)
@given(st.text(), st.integers(1, 300))
def test_safe_filename_invariants(name: str, max_bytes: int) -> None:
    result = safe_filename(name, max_bytes=max_bytes)
    if result is None:
        return
    assert result
    assert len(result.encode("utf-8")) <= max_bytes
    assert not set(result) & set('/\\<>:"|?*')
    assert not any(ord(c) < 32 or 0x7F <= ord(c) <= 0x9F for c in result)
    assert result[0] not in ". " and result[-1] not in ". "
    assert result not in (".", "..")
    assert safe_filename(result, max_bytes=max_bytes) == result
    assert unicodedata.is_normalized("NFC", result)


@settings(max_examples=2000)
@given(
    st.one_of(st.none(), st.text(), st.builds(lambda p: "https://example.com/" + p, st.text())),
    st.one_of(st.none(), ANY_TEXT, headers()),
    st.one_of(st.none(), st.sampled_from(["application/pdf", "text/plain; charset=utf-8", "x/y", ""]), st.text()),
    st.booleans(),
)
def test_download_filename_is_always_safe(
    url: str | None, header: str | None, content_type: str | None, strict: bool
) -> None:
    result = download_filename(url, header, content_type=content_type, strict=strict)
    assert result
    assert safe_filename(result) == result
