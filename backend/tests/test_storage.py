"""Tests for photo validation and mocked Supabase Storage uploads."""

from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from werkzeug.datastructures import FileStorage

from storage_utils import upload_photo_to_supabase, validate_photo


def _make_file(
    filename: str = "bear.jpg",
    content: bytes = b"\xff\xd8\xff\xe0fake-jpeg-bytes",
    content_type: str = "image/jpeg",
) -> FileStorage:
    """Create an in-memory ``FileStorage`` object simulating a multipart upload."""
    return FileStorage(
        stream=BytesIO(content),
        filename=filename,
        content_type=content_type,
    )


def test_validate_photo_accepts_valid_jpg_and_png(app):
    """JPG and PNG files under 5 MB should pass validation."""
    jpg_file = _make_file("bear.jpg", b"valid-bytes", "image/jpeg")
    png_file = _make_file("tracks.PNG", b"valid-bytes", "image/png")

    assert validate_photo(jpg_file) == (True, "")
    assert validate_photo(png_file) == (True, "")


def test_validate_photo_rejects_invalid_extensions_and_mimes(app):
    """Non-JPG/PNG extensions and spoofed MIME types must be rejected."""
    gif_file = _make_file("anim.gif", b"GIF89a", "image/gif")
    spoofed_mime = _make_file("bear.jpg", b"not-an-image", "application/octet-stream")
    no_name = _make_file("", b"bytes", "image/jpeg")

    assert validate_photo(gif_file)[0] is False
    assert validate_photo(spoofed_mime)[0] is False
    assert validate_photo(no_name)[0] is False


def test_validate_photo_rejects_empty_and_oversized_files(app):
    """Empty files (0 B) and files exceeding 5 MB must be rejected."""
    empty_file = _make_file("empty.jpg", b"", "image/jpeg")
    oversized_file = _make_file(
        "huge.jpg",
        b"0" * (5 * 1024 * 1024 + 1),
        "image/jpeg",
    )

    assert validate_photo(empty_file)[0] is False
    assert validate_photo(oversized_file)[0] is False


def test_upload_photo_to_supabase_uploads_and_returns_public_url(app):
    """Valid photo upload calls Supabase Storage with UUID path and returns URL."""
    photo = _make_file("bear.png", b"png-bytes", "image/png")

    mock_bucket = MagicMock()
    mock_bucket.get_public_url.return_value = (
        "https://test-project.supabase.co/storage/v1/object/public/sightings-photos/sightings/uuid.png"
    )
    mock_client = MagicMock()
    mock_client.storage.from_.return_value = mock_bucket

    with patch("storage_utils.get_supabase_client", return_value=mock_client):
        public_url = upload_photo_to_supabase(photo)

    mock_client.storage.from_.assert_called_once_with("sightings-photos")
    mock_bucket.upload.assert_called_once()

    upload_kwargs = mock_bucket.upload.call_args.kwargs
    assert upload_kwargs["path"].startswith("sightings/")
    assert upload_kwargs["path"].endswith(".png")
    assert upload_kwargs["file"] == b"png-bytes"
    assert upload_kwargs["file_options"] == {"content-type": "image/png"}
    assert public_url.startswith("https://test-project.supabase.co/")


def test_upload_photo_to_supabase_raises_value_error_without_calling_storage(app):
    """Invalid files must raise ValueError before touching Supabase Storage."""
    bad_file = _make_file("malware.exe", b"MZ...", "application/octet-stream")

    with patch("storage_utils.get_supabase_client") as mock_get_client:
        with pytest.raises(ValueError):
            upload_photo_to_supabase(bad_file)
        mock_get_client.assert_not_called()
