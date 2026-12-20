from __future__ import annotations

import pytest

from http_content_disposition import ContentDisposition, ContentDispositionError, get_filename, parse


def test_type_is_lower_case_and_attachment_semantics() -> None:
    assert parse("ATTACHMENT").type == "attachment"
    assert parse("Inline").is_inline
    assert not parse("Inline").is_attachment
    assert parse("form-data; name=field").is_attachment
    assert parse("x-unknown").is_attachment


def test_whitespace_around_everything() -> None:
    result = parse(' \tattachment \t; \tfilename \t= \t"a b" \t')
    assert result.filename == "a b"


def test_params_and_raw_params() -> None:
    result = parse("form-data; Name=\"field\"; FILENAME*=UTF-8''%E2%82%AC.txt; filename=EUR.txt")
    assert dict(result.params) == {"name": "field", "filename": "\u20ac.txt"}
    assert result.raw_params == (
        ("name", "field"),
        ("filename*", "UTF-8''%E2%82%AC.txt"),
        ("filename", "EUR.txt"),
    )


def test_params_are_read_only() -> None:
    result = parse("attachment; filename=a")
    with pytest.raises(TypeError):
        result.params["filename"] = "b"  # type: ignore[index]


def test_ext_value_language_is_accepted() -> None:
    assert parse("attachment; filename*=UTF-8'en-US'a%20b").filename == "a b"


def test_ext_value_charset_is_case_insensitive() -> None:
    assert parse("attachment; filename*=utf-8''%C3%A4").filename == "\u00e4"
    assert parse("attachment; filename*=Iso-8859-1''%E4").filename == "\u00e4"


@pytest.mark.parametrize(
    "header",
    [
        "attachment; filename*=UTF-7''+AGEAYgBj-",  # not a plain charset
        "attachment; filename*=unicode_escape''%5Cx41",
        "attachment; filename*=idna''xn--a",
        "attachment; filename*=no-such-charset''a",
        "attachment; filename*=UTF-8''%FF",  # invalid UTF-8
        "attachment; filename*=UTF-8''a%2",
        "attachment; filename*=UTF-8''a b",
        "attachment; filename*=UTF-8''a\"b",
    ],
)
def test_bad_ext_values_are_dropped(header: str) -> None:
    try:
        result = parse(header)
    except ContentDispositionError:
        return  # not even a valid header
    assert result.filename is None


def test_bad_ext_value_falls_back_to_plain_filename() -> None:
    assert parse("attachment; filename*=UTF-8''%FF; filename=plain.txt").filename == "plain.txt"


def test_lenient_invalid_utf8_is_replaced() -> None:
    assert parse("attachment; filename*=UTF-8''a%FFb", strict=False).filename == "a\ufffdb"


def test_ext_value_beats_continuation_beats_plain() -> None:
    header = "attachment; filename=plain; filename*0=cont; filename*=UTF-8''ext"
    assert parse(header).filename == "ext"
    assert parse("attachment; filename=plain; filename*0=cont").filename == "cont"


def test_continuation_details() -> None:
    assert parse("a; filename*0*=UTF-8''%C3; filename*1*=%A4").filename == "\u00e4"
    # An encoded segment without the charset in segment 0 is invalid.
    assert parse("a; filename*0=x; filename*1*=%41").filename is None
    # Bad value-chars in a later encoded segment.
    assert parse("a; filename*0*=UTF-8''x; filename*1*=a%2").filename is None
    # The same index twice is ambiguous.
    assert parse("a; filename*0=x; filename*0*=UTF-8''y").filename is None
    # Plain segments after an encoded first segment are encoded with its charset.
    assert parse("a; filename*0*=ISO-8859-1''%E4; filename*1=\"\u00e4\"").filename == "\u00e4\u00e4"
    # ... and must be representable in it.
    assert parse("a; filename*0*=US-ASCII''a; filename*1=\"\u00e4\"").filename is None
    # Unknown charset, and bytes that are not valid in the charset.
    assert parse("a; filename*0*=x-unknown''a; filename*1=b").filename is None
    assert parse("a; filename*0*=UTF-8''%C3; filename*1=b").filename is None
    assert parse("a; filename*0*=UTF-8''%C3; filename*1=b", strict=False).filename == "\ufffdb"
    # Quoted encoded segments are invalid in strict mode only.
    assert parse("a; filename*0*=\"UTF-8''%41\"").filename is None
    assert parse("a; filename*0*=\"UTF-8''%41\"", strict=False).filename == "A"


def test_lenient_continuation_repairs_utf8() -> None:
    header = 'a; filename*0="\u00c3"; filename*1="\u00a4"'
    assert parse(header).filename == "\u00c3\u00a4"
    assert parse(header, strict=False).filename == "\u00e4"


def test_non_latin1_text_in_quoted_string() -> None:
    # Some clients hand over header values already decoded as UTF-8.
    assert parse('attachment; filename="\u20ac.txt"').filename == "\u20ac.txt"


@pytest.mark.parametrize(
    "header",
    [
        "",
        " ",
        ";",
        "attachment;",
        "attachment; ",
        "attachment; filename",
        "attachment; filename=",
        'attachment; filename="a\x00b"',
        'attachment; filename="a\nb"',
        'attachment; filename="a\\',
        'attachment; filename="a\\\x01"',
        "attachment; filename=a; FILENAME=b",
        "attachment\x00",
    ],
)
def test_strict_rejects(header: str) -> None:
    with pytest.raises(ContentDispositionError):
        parse(header)


def test_lenient_skips_control_characters_in_values() -> None:
    result = parse('attachment; filename="a\nb"; name=x', strict=False)
    assert result.filename is None
    assert result.params == {"name": "x"}


def test_lenient_unquoted_value_keeps_quotes_and_backslashes() -> None:
    assert parse("attachment; filename=a\\b.txt", strict=False).filename == "a\\b.txt"
    assert get_filename("attachment; filename=a\\b.txt", strict=False) == "b.txt"


def test_type_errors() -> None:
    with pytest.raises(TypeError):
        parse(None)  # type: ignore[arg-type]
    assert parse(bytearray(b"inline")).is_inline


def test_bytes_are_iso_8859_1() -> None:
    assert parse(b'attachment; filename="\xe4.txt"').filename == "\u00e4.txt"
    assert parse(b'attachment; filename="\xc3\xa4.txt"', strict=False).filename == "\u00e4.txt"


def test_date_and_size_properties() -> None:
    result = parse('attachment; read-date="Wed, 12 Feb 1997 16:29:51 -0500"; size=1234')
    assert result.read_date is not None and result.read_date.year == 1997
    assert result.size == 1234
    assert result.creation_date is None
    bad = parse('attachment; creation-date="yesterday"; size=12a; modification-date="Wed, 99 Feb 1997"')
    assert bad.creation_date is None
    assert bad.modification_date is None
    assert bad.size is None
    assert parse('attachment; size="\u0661"').size is None  # non-ASCII digit


def test_get_filename() -> None:
    assert get_filename(None) is None
    assert get_filename(None, default="download") == "download"
    assert get_filename("attachment", default="download") == "download"
    assert get_filename('"attachment"', default="download") == "download"
    assert get_filename('attachment; filename=".."', default="download") == "download"
    assert get_filename('attachment; filename="../x.txt"', sanitize=False) == "../x.txt"
    assert get_filename(b"attachment; filename=x.txt") == "x.txt"


def test_dataclass_basics() -> None:
    result = parse("attachment; filename=a.txt")
    assert result == parse("attachment;filename=a.txt")
    assert isinstance(result, ContentDisposition)
    assert repr(result) == "ContentDisposition(type='attachment', params={'filename': 'a.txt'})"
    assert len({result, parse("attachment;filename=a.txt")}) == 1
    assert ContentDisposition("inline").params == {}
