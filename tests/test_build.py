from __future__ import annotations

import pytest

from http_content_disposition import build, parse


def test_plain() -> None:
    assert build() == "attachment"
    assert build(type="inline") == "inline"
    assert build("a.txt") == 'attachment; filename="a.txt"'
    assert build('say "hi"\\.txt') == 'attachment; filename="say \\"hi\\"\\\\.txt"'


def test_non_ascii() -> None:
    assert build("\u20ac rates.pdf") == "attachment; filename=\"_ rates.pdf\"; filename*=UTF-8''%E2%82%AC%20rates.pdf"
    assert build("\u00e9t\u00e9.txt", fallback=False) == "attachment; filename*=UTF-8''%C3%A9t%C3%A9.txt"
    assert build("\u00e9t\u00e9.txt", fallback="summer.txt") == (
        "attachment; filename=\"summer.txt\"; filename*=UTF-8''%C3%A9t%C3%A9.txt"
    )
    assert build("Stra\u00dfe \u00c6\u00f8\u0142.txt").startswith('attachment; filename="Strasse AEol.txt"')


def test_params() -> None:
    assert build(type="form-data", params={"name": "upload"}) == 'form-data; name="upload"'
    assert build("a", params={"x": "\u00e4"}) == "attachment; filename=\"a\"; x*=UTF-8''%C3%A4"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"filename": "a\r\nSet-Cookie: x=y"},
        {"filename": "a\x00"},
        {"filename": "a\x85"},
        {"filename": "\ud800"},
        {"filename": "a", "type": "attach ment"},
        {"filename": "a", "type": ""},
        {"filename": "\u00e4", "fallback": "\u00e4"},
        {"filename": "a", "params": {"bad name": "x"}},
        {"filename": "a", "params": {"x*": "x"}},
        {"filename": "a", "params": {"filename": "x"}},
        {"filename": "a", "params": {"Filename*0": "x"}},
        {"type": "form-data", "params": {"name": "upload", "name*0": "evil"}},
        {"type": "form-data", "params": {"a*b": "x"}},
        {"type": "form-data", "params": {"x": "a", "X": "b"}},
        {"filename": "a", "params": {"x": "a\nb"}},
    ],
)
def test_rejects(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        build(**kwargs)


def test_type_errors() -> None:
    with pytest.raises(TypeError):
        build(b"a")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        build("a", params={"x": 1})  # type: ignore[dict-item]


def test_round_trip_examples() -> None:
    for name in ["a.txt", "\u00e4", "\u20ac", "a b;c=d\"e'f%41", "\U0001f600.png"]:
        assert parse(build(name)).filename == name
