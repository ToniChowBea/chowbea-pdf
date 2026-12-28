"""Upload guard rails: oversize (413), empty and non-PDF (400) files are rejected.

Every rejection must leave nothing behind: no queued job, nothing published,
and no temporary workspace left on disk.
"""

import secrets
import tempfile

import pytest

import app.routers.pdf as pdf_router

_LIMIT = 1024


@pytest.fixture
def small_limit(monkeypatch):
    """Shrink the upload cap so oversize uploads stay tiny in tests."""
    monkeypatch.setattr(pdf_router, "_MAX_UPLOAD_BYTES", _LIMIT)
    return _LIMIT


@pytest.fixture
def temp_root(tmp_path, monkeypatch):
    """Point tempfile at an isolated dir so leftover workspaces are visible."""
    root = tmp_path / "tmp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    return root


def _assert_nothing_left(registry, fake_queue, temp_root):
    assert registry.queue_size() == 0
    assert fake_queue.published == []
    assert list(temp_root.iterdir()) == []


def _oversized_pdf() -> bytes:
    # Starts with the PDF magic bytes so only the size check can reject it.
    return b"%PDF-1.7\n" + b"0" * (_LIMIT + 1)


def test_compress_rejects_oversized_pdf_with_413(
    client, registry, fake_queue, small_limit, temp_root
):
    response = client.post(
        "/pdf/compress",
        files=[("files", ("big.pdf", _oversized_pdf(), "application/pdf"))],
    )
    assert response.status_code == 413
    assert "big.pdf" in response.json()["detail"]
    assert "MB limit" in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)


def test_merge_cleans_up_earlier_files_when_a_later_one_is_too_big(
    client, registry, fake_queue, pdf_bytes, small_limit, temp_root
):
    assert len(pdf_bytes) <= small_limit
    response = client.post(
        "/pdf/merge",
        files=[
            ("files", ("ok.pdf", pdf_bytes, "application/pdf")),
            ("files", ("big.pdf", _oversized_pdf(), "application/pdf")),
        ],
    )
    assert response.status_code == 413
    assert "big.pdf" in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)


def test_upload_exactly_at_the_limit_is_accepted(
    client, registry, fake_queue, small_limit, temp_root
):
    at_limit = b"%PDF-1.7\n" + b"0" * (_LIMIT - len(b"%PDF-1.7\n"))
    assert len(at_limit) == _LIMIT
    response = client.post(
        "/pdf/compress",
        files=[("files", ("edge.pdf", at_limit, "application/pdf"))],
    )
    assert response.status_code == 202
    assert fake_queue.published == [response.json()["job_id"]]
    # Sanity check: workspaces really land in temp_root, so the cleanup asserts bite.
    assert any(temp_root.iterdir())


def test_convert_rejects_oversized_source_with_413(
    client, registry, fake_queue, small_limit, temp_root
):
    response = client.post(
        "/pdf/convert",
        files=[("files", ("notes.md", b"# hi\n" * _LIMIT, "text/markdown"))],
        data={"target": "html"},
    )
    assert response.status_code == 413
    assert "notes.md" in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)


@pytest.mark.parametrize(
    ("path", "files", "data"),
    [
        ("/pdf/compress", [("files", ("empty.pdf", b"", "application/pdf"))], {}),
        ("/pdf/unlock", {"file": ("empty.pdf", b"", "application/pdf")}, {"password": secrets.token_urlsafe(12)}),
        ("/pdf/convert", [("files", ("empty.md", b"", "text/markdown"))], {"target": "html"}),
    ],
)
def test_empty_upload_is_rejected_with_400(
    client, registry, fake_queue, temp_root, path, files, data
):
    response = client.post(path, files=files, data=data)
    assert response.status_code == 400
    assert "is empty" in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)


def test_merge_rejects_a_non_pdf_among_valid_files_with_400(
    client, registry, fake_queue, pdf_bytes, temp_root
):
    response = client.post(
        "/pdf/merge",
        files=[
            ("files", ("ok.pdf", pdf_bytes, "application/pdf")),
            ("files", ("fake.pdf", b"PK\x03\x04 not a pdf", "application/pdf")),
        ],
    )
    assert response.status_code == 400
    assert "fake.pdf" in response.json()["detail"]
    assert "not a valid PDF" in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)



def _single_file_cases():
    """Each single-file tool with the extra form fields it needs to pass validation."""
    return [
        pytest.param("/pdf/unlock", {"password": secrets.token_urlsafe(12)}, id="unlock"),
        pytest.param("/pdf/lock", {"password": secrets.token_urlsafe(12)}, id="lock"),
        pytest.param("/pdf/rotate", {"pages": '[{"index": 0, "rotation": 90}]'}, id="rotate"),
        pytest.param("/pdf/split", {"parts": '[{"pages": [0]}]'}, id="split"),
    ]


@pytest.mark.parametrize(("path", "data"), _single_file_cases())
def test_single_file_tools_reject_oversized_pdf_with_413(
    client, registry, fake_queue, small_limit, temp_root, path, data
):
    response = client.post(
        path,
        files={"file": ("big.pdf", _oversized_pdf(), "application/pdf")},
        data=data,
    )
    assert response.status_code == 413
    assert "big.pdf" in response.json()["detail"]
    assert "MB limit" in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)


@pytest.mark.parametrize(("path", "data"), _single_file_cases())
def test_single_file_tools_reject_non_pdf_with_400(
    client, registry, fake_queue, temp_root, path, data
):
    response = client.post(
        path,
        files={"file": ("fake.pdf", b"PK\x03\x04 not a pdf", "application/pdf")},
        data=data,
    )
    assert response.status_code == 400
    assert "fake.pdf" in response.json()["detail"]
    assert "not a valid PDF" in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)


@pytest.mark.parametrize(
    ("path", "data", "detail"),
    [
        pytest.param("/pdf/lock", {"password": ""}, "password is required", id="lock-no-password"),
        pytest.param("/pdf/rotate", {"pages": "not json"}, "Invalid page list", id="rotate-bad-pages"),
        pytest.param("/pdf/split", {"parts": "[]"}, "Invalid parts list", id="split-no-parts"),
    ],
)
def test_bad_form_fields_are_rejected_before_anything_is_written(
    client, registry, fake_queue, pdf_bytes, temp_root, path, data, detail
):
    response = client.post(
        path,
        files={"file": ("ok.pdf", pdf_bytes, "application/pdf")},
        data=data,
    )
    assert response.status_code == 400
    assert detail in response.json()["detail"]
    _assert_nothing_left(registry, fake_queue, temp_root)


# Client-supplied names that include a directory prefix; errors must show only the basename.
_WINDOWS_PATH_NAME = r"C:\Users\me\Documents\report.pdf"
_DOTDOT_PATH_NAME = "../x/report.pdf"
_PATH_FILENAMES = [
    pytest.param(_WINDOWS_PATH_NAME, id="windows-path"),
    pytest.param(_DOTDOT_PATH_NAME, id="dotdot-path"),
]


def _assert_detail_uses_basename_only(detail: str, filename: str) -> None:
    """Error text names the file by basename and never echoes the client path."""
    assert "report.pdf" in detail
    assert filename not in detail
    # Directory fragments from the Windows and ../ fixtures must not leak.
    assert "Users" not in detail
    assert "Documents" not in detail
    assert "../" not in detail
    assert "x/" not in detail


@pytest.mark.parametrize("filename", _PATH_FILENAMES)
def test_non_pdf_upload_error_uses_sanitised_basename(
    client, registry, fake_queue, temp_root, filename
):
    response = client.post(
        "/pdf/compress",
        files=[("files", (filename, b"PK\x03\x04 not a pdf", "application/pdf"))],
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "not a valid PDF" in detail
    _assert_detail_uses_basename_only(detail, filename)
    _assert_nothing_left(registry, fake_queue, temp_root)


@pytest.mark.parametrize("filename", _PATH_FILENAMES)
def test_empty_upload_error_uses_sanitised_basename(
    client, registry, fake_queue, temp_root, filename
):
    response = client.post(
        "/pdf/compress",
        files=[("files", (filename, b"", "application/pdf"))],
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "is empty" in detail
    _assert_detail_uses_basename_only(detail, filename)
    _assert_nothing_left(registry, fake_queue, temp_root)


@pytest.mark.parametrize("filename", _PATH_FILENAMES)
def test_oversized_upload_error_uses_sanitised_basename(
    client, registry, fake_queue, small_limit, temp_root, filename
):
    response = client.post(
        "/pdf/compress",
        files=[("files", (filename, _oversized_pdf(), "application/pdf"))],
    )
    assert response.status_code == 413
    detail = response.json()["detail"]
    assert "MB limit" in detail
    _assert_detail_uses_basename_only(detail, filename)
    _assert_nothing_left(registry, fake_queue, temp_root)
