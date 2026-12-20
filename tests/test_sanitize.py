from __future__ import annotations

import pytest

from http_content_disposition import safe_filename


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("report.pdf", "report.pdf"),
        ("../../etc/passwd", "passwd"),
        ("..\\..\\windows\\system.ini", "system.ini"),
        ("C:\\Users\\x\\evil.exe", "evil.exe"),
        ("/abs/path/", None),
        ("..", None),
        (".", None),
        ("", None),
        ("   ", None),
        (".bashrc", "bashrc"),
        ("name. . .", "name"),
        ("a\x00b\x1fc\x7fd\x85e", "abcde"),
        ("invoice\u202egpj.exe", "invoicegpj.exe"),
        ('a<b>c:d"e|f?g*h', "a_b_c_d_e_f_g_h"),
        ("CON", "_CON"),
        ("con.txt", "_con.txt"),
        ("Nul.tar.gz", "_Nul.tar.gz"),
        ("COM1", "_COM1"),
        ("lpt\u00b9.txt", "_lpt\u00b9.txt"),
        ("CONIN$", "_CONIN$"),
        ("CONSOLE.txt", "CONSOLE.txt"),
        ("COM10", "COM10"),
        ("a\u0308.txt", "\u00e4.txt"),
        ("\ufeffbom.txt", "bom.txt"),
        ("line\u2028sep", "linesep"),
        ("\ud800lone.txt", "lone.txt"),
        ("\u00a0nbsp\u3000", "nbsp"),
    ],
)
def test_examples(name: str, expected: str | None) -> None:
    assert safe_filename(name) == expected


def test_replacement() -> None:
    assert safe_filename("a:b", replacement="-") == "a-b"
    assert safe_filename("a:b", replacement="") == "ab"
    assert safe_filename("CON", replacement="") == "_CON"
    for bad in ("/", "\\", ":", "\x00", " ", "."):
        with pytest.raises(ValueError):
            safe_filename("a", replacement=bad)


def test_truncation_keeps_extension() -> None:
    result = safe_filename("a" * 300 + ".pdf")
    assert result == "a" * 251 + ".pdf"
    assert safe_filename("a" * 300) == "a" * 255
    assert safe_filename("b" * 10 + "." + "x" * 300, max_bytes=20) == "b" * 10 + "." + "x" * 9


def test_truncation_never_splits_characters() -> None:
    name = "\u20ac" * 100 + ".txt"  # 3 bytes each
    result = safe_filename(name)
    assert result is not None
    assert len(result.encode("utf-8")) <= 255
    assert result.endswith(".txt")
    combining = "e\u0301" * 200  # no NFC form for all: \u00e9 is composed
    assert safe_filename(combining, max_bytes=5) == "\u00e9\u00e9"
    # A base letter with a mark that has no precomposed form keeps its mark.
    result = safe_filename("q\u0307" * 10, max_bytes=4)
    assert result == "q\u0307"


def test_nfc_after_removing_characters() -> None:
    import unicodedata

    result = safe_filename("e\u200e\u0301.txt")
    assert result == "\u00e9.txt"
    assert unicodedata.is_normalized("NFC", result)


def test_truncating_a_base_letter_with_many_marks() -> None:
    result = safe_filename("a" + "\u0301" * 300 + ".txt")
    assert result is not None and result.startswith("\u00e1") and result.endswith(".txt")
    assert len(result.encode("utf-8")) <= 255
    assert safe_filename("a" + "\u0301" * 300) is not None


def test_reserved_name_with_tiny_limits() -> None:
    assert safe_filename("CON", max_bytes=1) == "C"
    assert safe_filename("CON", max_bytes=3) == "_CO"


def test_arguments() -> None:
    with pytest.raises(TypeError):
        safe_filename(b"x")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        safe_filename("x", max_bytes=0)
