"""Uploaded filenames are reduced to a safe basename before they are stored or zipped."""

import pytest

from app.routers.pdf import _safe_name


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("report.pdf", "report.pdf"),
        ("folder/report.pdf", "report.pdf"),
        ("../../etc/report.pdf", "report.pdf"),
        ("C:\\Users\\me\\Documents\\report.pdf", "report.pdf"),
        ("..\\..\\report.pdf", "report.pdf"),
        ("my report (final).pdf", "my report (final).pdf"),
    ],
)
def test_keeps_only_the_basename(filename, expected):
    assert _safe_name(filename, "document.pdf") == expected


@pytest.mark.parametrize("filename", [None, "", ".", "..", "/", "folder/..", "..\\.."])
def test_unusable_names_fall_back(filename):
    assert _safe_name(filename, "document.pdf") == "document.pdf"
