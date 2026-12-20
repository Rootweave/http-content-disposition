from __future__ import annotations

import pytest

from http_content_disposition import download_filename, safe_filename
from http_content_disposition._download import EXTENSIONS


@pytest.mark.parametrize(
    ("url", "header", "expected"),
    [
        ("https://example.com/a/b/report.pdf", None, "report.pdf"),
        ("https://example.com/a/b/report.pdf?x=1&y=2#frag", None, "report.pdf"),
        ("https://example.com/Q3%20report.pdf", None, "Q3 report.pdf"),
        ("https://example.com/na%C3%AFve.txt", None, "naïve.txt"),
        ("https://example.com/bad%FFbyte.txt", None, "bad�byte.txt"),
        ("https://example.com/a%2Fb%5Cc.txt", None, "a_b_c.txt"),
        ("https://example.com/..%2F..%2Fetc%2Fpasswd", None, "_.._etc_passwd"),
        ("https://example.com/dir/", None, "download"),
        ("https://example.com", None, "download"),
        ("https://example.com/..", None, "download"),
        ("https://example.com/%2E%2E", None, "download"),
        ("https://example.com/CON", None, "_CON"),
        ("data:text/plain,hello", None, "download"),
        ("blob:https://example.com/550e8400", None, "download"),
        ("relative/path/file.bin", None, "file.bin"),
        ("http://[::1/bad", None, "bad"),
        ("https:\\\\evil.com\\x.pdf", None, "x.pdf"),
        ("https://evil.com\\x.pdf", None, "x.pdf"),
        ("https:example.com", None, "download"),
        ("https:/example.com", None, "download"),
        ("https:example.com/a.pdf", None, "a.pdf"),
        ("https:///example.com/a.pdf", None, "a.pdf"),
        ("HTTPS://example.com/a.pdf", None, "a.pdf"),
        (" \x00https://example.com/a.pdf\x1f ", None, "a.pdf"),
        ("https://example.com/re\tpo\nrt.pdf", None, "report.pdf"),
        ("file:///C:/Users/x/a.pdf", None, "a.pdf"),
        ("file:///a.pdf", None, "a.pdf"),
        ("file://host/share/a.pdf", None, "a.pdf"),
        ("file:a.pdf", None, "a.pdf"),
        ("urn:a\\b", None, "a_b"),
        ("x-custom://host/a\\b.pdf", None, "a_b.pdf"),
        ("x-custom:/a.pdf", None, "a.pdf"),
        ("dir\\sub\\a.pdf", None, "a.pdf"),
        ("\\\\host\\a.pdf", None, "a.pdf"),
        ("\\\\host", None, "download"),
        ("/a/b.pdf", None, "b.pdf"),
        ("https://example.com/a.pdf#x/y.txt", None, "a.pdf"),
        ("https://example.com/a.pdf?x=/y.txt#z", None, "a.pdf"),
        ("", None, "download"),
        (None, None, "download"),
        ("https://example.com/get?id=7", 'attachment; filename="data.csv"', "data.csv"),
        ("https://example.com/x.pdf", 'attachment; filename="../../.bashrc"', "bashrc"),
        ("https://example.com/x.pdf", "attachment", "x.pdf"),
        ("https://example.com/x.pdf", '"invalid"', "x.pdf"),
        ("https://example.com/x.pdf", 'attachment; filename=".."', "x.pdf"),
        ("https://example.com/x.pdf", b"attachment; filename*=UTF-8''%E2%82%AC.pdf", "€.pdf"),
    ],
)
def test_candidates(url: str | None, header: str | bytes | None, expected: str) -> None:
    assert download_filename(url, header) == expected


def test_strict_is_passed_on() -> None:
    header = "attachment; filename=my file.pdf"
    assert download_filename("https://example.com/x", header) == "x"
    assert download_filename("https://example.com/x", header, strict=False) == "my file.pdf"


@pytest.mark.parametrize(
    ("name_url", "content_type", "expected"),
    [
        ("https://example.com/export", "application/pdf", "export.pdf"),
        ("https://example.com/export", "Application/PDF; charset=binary", "export.pdf"),
        ("https://example.com/export", b"image/png", "export.png"),
        ("https://example.com/export.csv", "application/pdf", "export.csv"),
        ("https://example.com/v1.2", "application/json", "v1.2"),
        ("https://example.com/archive.tar", "application/gzip", "archive.tar"),
        ("https://example.com/export", "application/octet-stream", "export"),
        ("https://example.com/export", "application/x-msdownload", "export"),
        ("https://example.com/export", "text/javascript", "export"),
        ("https://example.com/export", "nonsense", "export"),
        ("https://example.com/name.", "text/plain", "name.txt"),
        ("https://example.com/", "text/html", "download.html"),
    ],
)
def test_content_type(name_url: str, content_type: str | bytes, expected: str) -> None:
    assert download_filename(name_url, content_type=content_type) == expected


def test_extension_respects_length_limit() -> None:
    url = "https://example.com/" + "a" * 300
    result = download_filename(url, content_type="application/pdf")
    assert result.endswith(".pdf")
    assert len(result.encode("utf-8")) <= 255


def test_default() -> None:
    assert download_filename(None, default="index.html") == "index.html"
    for bad in ("", "../x", "a/b", "CON", ".hidden"):
        with pytest.raises(ValueError):
            download_filename("https://example.com/x", default=bad)


def test_extension_table_is_safe() -> None:
    dangerous = {".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".js", ".jse", ".vbs", ".ps1", ".sh", ".jar", ".apk"}
    dangerous |= {".doc", ".xls", ".ppt", ".docm", ".xlsm", ".pptm"}
    for media_type, extension in EXTENSIONS.items():
        assert media_type == media_type.lower()
        assert extension not in dangerous
        assert safe_filename("x" + extension) == "x" + extension
