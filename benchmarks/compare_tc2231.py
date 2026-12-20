"""Score Content-Disposition parsers against the tc2231 test suite.

Run from the repository root:

    uv run --with pyrfc6266 --with rfc6266-parser --with werkzeug --with aiohttp \\
        python benchmarks/compare_tc2231.py

For each case the question is: which file name does a downloader end up
with? An invalid header must yield no file name. A library passes a case if
its answer equals the one tc2231 prescribes (tests/tc2231.json), or one of
the alternatives the suite explicitly allows (ALSO_OK). Exceptions count as
"no file name".

Valid and invalid headers are scored separately: accepting an invalid header
is a choice some libraries make on purpose, while a wrong file name for a
valid header is a bug.
"""

from __future__ import annotations

import email.message
import email.policy
import json
import pathlib
import sys
import warnings
from collections.abc import Callable
from importlib import metadata

CASES = json.loads((pathlib.Path(__file__).parent.parent / "tests" / "tc2231.json").read_text("utf-8"))

# tc2231 allows dropping the path ("Either ignore the filename altogether, or
# discard the path information") and either value for attfnboth3.
ALSO_OK: dict[str, set[str | None]] = {
    "attabspath": {"foo.html", None},
    "attabspathwin": {"foo.html", None},
    "attwithfn2231abspathdisguised": {"foo.html", None},
    "attfnboth3": {"euro-sign=\u20ac", None},
}


def ours(header: str) -> str | None:
    from http_content_disposition import get_filename

    return get_filename(header, sanitize=False)


def pyrfc6266(header: str) -> str | None:
    import pyrfc6266

    return pyrfc6266.parse_filename(header) if pyrfc6266.parse(header) else None


def pyrfc6266_parse(header: str) -> str | None:
    import pyrfc6266

    _, params = pyrfc6266.parse(header)
    for param in params:
        if param.name == "filename*":
            return param.value
    for param in params:
        if param.name == "filename":
            return param.value
    return None


def rfc6266_parser(header: str) -> str | None:
    import rfc6266_parser

    return rfc6266_parser.parse_headers(header).filename_unsafe


def werkzeug(header: str) -> str | None:
    from werkzeug.http import parse_options_header

    _, options = parse_options_header(header)
    return options.get("filename")


def stdlib_email(header: str) -> str | None:
    message = email.message.EmailMessage(policy=email.policy.HTTP)
    message["Content-Disposition"] = header
    return message.get_filename()


def aiohttp(header: str) -> str | None:
    from aiohttp.multipart import content_disposition_filename, parse_content_disposition

    _, params = parse_content_disposition(header)
    return content_disposition_filename(params)


PARSERS: dict[str, tuple[str | None, Callable[[str], str | None]]] = {
    "http-content-disposition": ("http-content-disposition", ours),
    "pyrfc6266 (parse + filename*/filename)": ("pyrfc6266", pyrfc6266_parse),
    "rfc6266-parser (filename_unsafe)": ("rfc6266-parser", rfc6266_parser),
    "werkzeug.http.parse_options_header": ("werkzeug", werkzeug),
    "aiohttp.multipart.parse_content_disposition": ("aiohttp", aiohttp),
    "email.message (stdlib, policy=HTTP)": (None, stdlib_email),
}


def main() -> None:
    warnings.simplefilter("ignore")
    valid = [case for case in CASES if case["valid"]]
    invalid = [case for case in CASES if not case["valid"]]
    verbose = "-v" in sys.argv
    print(f"tc2231: {len(valid)} valid and {len(invalid)} invalid headers, Python {sys.version.split()[0]}\n")
    print("| Library | Version | Valid: correct file name | Invalid: rejected |")
    print("|---|---|---:|---:|")
    for label, (dist, func) in PARSERS.items():
        try:
            version = metadata.version(dist) if dist else "stdlib"
        except metadata.PackageNotFoundError:
            print(f"| {label} | not installed | | |")
            continue
        failures = []
        for case in CASES:
            expected = case["filename"] if case["valid"] else None
            try:
                got = func(case["header"])
            except Exception as exc:  # noqa: BLE001 - any crash means "no file name"
                got = None if expected is None else f"<{type(exc).__name__}>"
            if got != expected and got not in ALSO_OK.get(case["id"], ()):
                failures.append((case, expected, got))
        bad_valid = sum(1 for case, _, _ in failures if case["valid"])
        bad_invalid = len(failures) - bad_valid
        print(
            f"| {label} | {version} | {len(valid) - bad_valid}/{len(valid)} "
            f"| {len(invalid) - bad_invalid}/{len(invalid)} |"
        )
        if verbose:
            for case, expected, got in failures:
                print(f"|   {case['id']} | expected {expected!r} | got {got!r} | |")


if __name__ == "__main__":
    main()
