"""Julian Reschke's test cases for Content-Disposition (http://test.greenbytes.de/tech/tc2231/).

tc2231.json holds every case of the suite with the result it prescribes for
a strict parser: either the header is invalid and must be ignored, or the
disposition type and file name a recipient should arrive at.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from http_content_disposition import ContentDispositionError, get_filename, parse

CASES = json.loads((pathlib.Path(__file__).parent / "tc2231.json").read_text("utf-8"))
BY_ID = {case["id"]: case for case in CASES}


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_strict(case: dict) -> None:
    if not case["valid"]:
        with pytest.raises(ContentDispositionError):
            parse(case["header"])
        assert get_filename(case["header"], sanitize=False) is None
        return
    result = parse(case["header"])
    assert result.type == case["type"]
    assert result.filename == case["filename"]
    assert get_filename(case["header"], sanitize=False) == case["filename"]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_strict_bytes(case: dict) -> None:
    # The suite's headers are ISO-8859-1 on the wire.
    raw = case["header"].encode("iso-8859-1")
    if not case["valid"]:
        with pytest.raises(ContentDispositionError):
            parse(raw)
        return
    assert parse(raw).filename == case["filename"]


# Where lenient parsing differs from strict parsing, and why.
LENIENT = {
    # UTF-8 that was decoded as ISO-8859-1 is repaired.
    "attwithutf8fnplain": ("attachment", "foo-ä.html"),
    # Quoted ext-values are decoded.
    "attwithfn2231quot": ("attachment", "foo-ä.html"),
    # Values run to the next ';'.
    "attwithtokfncommanq": ("attachment", "foo,bar.html"),
    "attwithasciifilenamenq": ("attachment", "foo.html"),
    "attwithasciifilenamenqws": ("attachment", "foo bar.html"),
    "attfnbrokentoken": ("attachment", "foo[1](2).html"),
    "attfnbrokentokeniso": ("attachment", "foo-ä.html"),
    "attfnbrokentokenutf": ("attachment", "foo-ä.html"),
    "attmultinstances": ("attachment", "foo.html, attachment"),
    "attmissingdelim2": ("attachment", "bar foo=foo"),
    "attbrokenquotedfn3": ("attachment", 'foo"bar'),
    # Empty parameters are skipped.
    "attwithasciifilenamenqs": ("attachment", "foo.html"),
    "attemptyparam": ("attachment", "foo"),
    # Text after the closing quote is skipped; an open quote runs to the end.
    "attbrokenquotedfn": ("attachment", "foo.html"),
    "attbrokenquotedfn2": ("attachment", "bar"),
    # Parameters without '=' are skipped; the first of two filenames wins.
    "attandinline": ("inline", "foo.html"),
    "attandinline2": ("attachment", "foo.html"),
    "attmissingdelim": ("attachment", None),
    "attwith2filenames": ("attachment", "foo.html"),
    # The value of a token-looking parameter starting with '=' is kept as is.
    "attrfc2047token": ("attachment", "=?ISO-8859-1?Q?foo-=E4.html?="),
}
# Still rejected: the disposition type is missing or not a token.
LENIENT_INVALID = {
    "inlonlyquoted",
    "attonlyquoted",
    "attmissingdisposition",
    "attmissingdisposition2",
    "attmissingdisposition3",
    "attmissingdisposition4",
    "emptydisposition",
    "doublecolon",
    "attmissingdelim3",
    "attreversed",
}


def test_lenient_tables_name_real_cases() -> None:
    assert set(LENIENT) <= set(BY_ID)
    assert LENIENT_INVALID <= set(BY_ID)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_lenient(case: dict) -> None:
    if case["id"] in LENIENT_INVALID:
        with pytest.raises(ContentDispositionError):
            parse(case["header"], strict=False)
        return
    result = parse(case["header"], strict=False)
    if case["id"] in LENIENT:
        expected_type, expected_filename = LENIENT[case["id"]]
    else:
        assert case["valid"], "an invalid case needs a lenient expectation"
        expected_type, expected_filename = case["type"], case["filename"]
    assert (result.type, result.filename) == (expected_type, expected_filename)


def test_sanitized_paths() -> None:
    assert get_filename(BY_ID["attabspath"]["header"]) == "foo.html"
    assert get_filename(BY_ID["attabspathwin"]["header"]) == "foo.html"
    assert get_filename(BY_ID["attwithfn2231abspathdisguised"]["header"]) == "foo.html"
    # NFC normalization joins the combining diaeresis.
    assert get_filename(BY_ID["attwithfn2231utf8comp"]["header"]) == "foo-ä.html"


def test_dates() -> None:
    created = parse(BY_ID["attcdate"]["header"]).creation_date
    modified = parse(BY_ID["attmdate"]["header"]).modification_date
    assert created is not None and modified is not None
    assert created.isoformat() == "1997-02-12T16:29:51-05:00"
    assert modified == created
