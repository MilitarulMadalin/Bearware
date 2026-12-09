"""Supabase Storage helpers for validating and uploading sighting photos.

Enforces the project constraints (JPG/PNG only, max 5 MB) before uploading
files into the configured Supabase Storage bucket and returning the public URL.
"""

from pathlib import Path
from uuid import uuid4

from flask import current_app
from werkzeug.datastructures import FileStorage

from extensions import get_supabase_client


def validate_photo(file_storage: FileStorage) -> tuple[bool, str]:
    """Validate file presence, extension, MIME type, and size (<= 5 MB).

    Returns:
        A ``(is_valid, error_message)`` tuple. When ``is_valid`` is True,
        ``error_message`` is an empty string.
    """
    if not file_storage or not file_storage.filename:
        return False, "No photo file provided."

    ext = Path(file_storage.filename).suffix.lower().lstrip(".")
    allowed_exts = current_app.config.get("ALLOWED_PHOTO_EXTENSIONS", {"jpg", "jpeg", "png"})
    if ext not in allowed_exts:
        return False, "Invalid file extension. Only JPG and PNG images are allowed."

    allowed_mimes = current_app.config.get(
        "ALLOWED_PHOTO_MIME_TYPES", {"image/jpeg", "image/png"}
    )
    if file_storage.mimetype not in allowed_mimes:
        return False, "Invalid MIME type. Only image/jpeg and image/png are allowed."

    # Check raw payload size without consuming the stream permanently.
    file_storage.stream.seek(0, 2)
    size_bytes = file_storage.stream.tell()
    file_storage.stream.seek(0)

    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024)
    if size_bytes == 0:
        return False, "Uploaded photo file is empty."
    if size_bytes > max_bytes:
        return False, "Photo exceeds the maximum allowed size of 5 MB."

    return True, ""


def upload_photo_to_supabase(file_storage: FileStorage) -> str:
    """Validate and upload a photo to Supabase Storage, returning its public URL.

    Raises:
        ValueError: If the uploaded file fails type or size validation.
        RuntimeError: If Supabase Storage credentials are missing or upload fails.
    """
    is_valid, error_message = validate_photo(file_storage)
    if not is_valid:
        raise ValueError(error_message)

    ext = Path(file_storage.filename).suffix.lower()
    # Use a UUID filename to avoid collisions and sanitize user-supplied names.
    object_path = f"sightings/{uuid4().hex}{ext}"
    bucket_name = current_app.config.get("SUPABASE_BUCKET", "sightings-photos")

    file_bytes = file_storage.read()
    client = get_supabase_client()
    storage_bucket = client.storage.from_(bucket_name)

    storage_bucket.upload(
        path=object_path,
        file=file_bytes,
        file_options={"content-type": file_storage.mimetype},
    )
    return storage_bucket.get_public_url(object_path)


def check_storage_bucket() -> tuple[bool, str]:
    """Verify connectivity to the configured Supabase Storage bucket.

    Used by the ``/health`` endpoint during setup verification to ensure both
    the Supabase API key and bucket name are configured correctly.
    """
    bucket_name = current_app.config.get("SUPABASE_BUCKET", "sightings-photos")
    try:
        client = get_supabase_client()
        # Listing up to 1 item confirms valid credentials and bucket existence.
        client.storage.from_(bucket_name).list(options={"limit": 1})
        return True, f"Bucket '{bucket_name}' is reachable."
    except Exception as exc:  # pragma: no cover - diagnostic health check
        return False, str(exc)
