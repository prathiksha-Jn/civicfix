"""
Module 1 — Authentication, CSRF Protection, RBAC & Secure Upload Utilities.
"""

import secrets
import uuid
from functools import wraps
from pathlib import Path

from flask import abort, current_app, flash, redirect, request, session, url_for
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models.core import User


def get_current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    user = db.session.get(User, uid)
    if not user or not user.is_active:
        session.clear()
        return None
    return user


def dashboard_url_for_role(role: str) -> str:
    mapping = {
        "citizen": "citizen.dashboard",
        "admin": "admin.dashboard",
        "officer": "officer.dashboard",
        "worker": "worker.dashboard",
    }
    return url_for(mapping.get(role, "public.landing"))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not get_current_user():
            if request.path.startswith("/api/"):
                return {"error": "Authentication required."}, 401
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if not user:
                if request.path.startswith("/api/"):
                    return {"error": "Authentication required."}, 401
                flash("Please sign in to access this workspace.", "warning")
                return redirect(url_for("auth.login", next=request.path))
            if user.role not in allowed_roles:
                if request.path.startswith("/api/"):
                    return {"error": "Insufficient permissions."}, 403
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def get_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_hex(24)
        session["_csrf_token"] = token
    return token


def validate_csrf_token() -> bool:
    if current_app.config.get("TESTING") and not current_app.config.get("WTF_CSRF_ENABLED", True):
        return True
    expected = session.get("_csrf_token")
    if not expected:
        return False
    provided = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
    )
    if not provided:
        return False
    return secrets.compare_digest(str(expected), str(provided))


def generate_reference_code() -> str:
    """Generate a human-friendly unique complaint tracking reference like CFX-2026-A8K2."""
    from datetime import datetime, timezone

    from app.models.complaint import Complaint

    year = datetime.now(timezone.utc).year
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(20):
        suffix = "".join(secrets.choice(alphabet) for _ in range(5))
        code = f"CFX-{year}-{suffix}"
        if not Complaint.query.filter_by(reference_code=code).first():
            return code
    return f"CFX-{year}-{uuid.uuid4().hex[:6].upper()}"


def save_uploaded_image(file_storage) -> tuple[str | None, str | None, str | None]:
    """
    Validate and securely store an uploaded image file inside instance/uploads.
    Returns (stored_filename, original_filename, error_message).
    """
    if not file_storage or not file_storage.filename:
        return None, None, None

    original_name = secure_filename(file_storage.filename)
    if "." not in original_name:
        return None, None, "Uploaded file must have a valid image extension (PNG, JPG, JPEG, WEBP)."

    ext = original_name.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
    if ext not in allowed:
        return None, None, f"Unsupported image format '.{ext}'. Allowed formats: {', '.join(sorted(allowed)).upper()}."

    # Verify the file bytes are actually a valid image using Pillow
    try:
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img.verify()
        file_storage.stream.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        return None, None, "The uploaded file is corrupted or not a valid image."

    max_bytes = current_app.config.get("MAX_UPLOAD_MB", 5) * 1024 * 1024
    file_storage.stream.seek(0, 2)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if size > max_bytes:
        return None, None, f"Image exceeds the maximum allowed size of {current_app.config.get('MAX_UPLOAD_MB', 5)} MB."

    stored_name = f"{uuid.uuid4().hex}.{ext}"
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = upload_dir / stored_name

    # Re-save normalized safe image (strips suspicious metadata/payloads)
    try:
        with Image.open(file_storage.stream) as img:
            fmt_map = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP"}
            save_fmt = fmt_map.get(ext, "PNG")
            if save_fmt == "JPEG" and img.mode in ("RGBA", "P", "LA"):
                img = img.convert("RGB")
            img.thumbnail((1600, 1600))
            img.save(target_path, format=save_fmt, optimize=True)
    except Exception:
        return None, None, "Failed to process the uploaded image. Please try a different photo."

    return stored_name, original_name[:180], None
