"""One private reference photo per draft and immutable published snapshot."""

import base64
import io
import json

from flask import current_app, request
from itsdangerous import BadSignature, Signer
from PIL import Image, ImageOps

MAX_BYTES = 8 * 1024**2
MAX_PIXELS = 25_000_000


class InvalidPhoto(ValueError):
    pass


def normalize(upload):
    """Decode JPEG only, honour camera rotation and discard original metadata."""
    raw = upload.stream.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise InvalidPhoto
    try:
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as picture:
            if picture.width * picture.height > MAX_PIXELS:
                raise InvalidPhoto
            picture.draft("RGB", (1600, 1600))
            picture.thumbnail((1600, 1600))
            oriented = ImageOps.exif_transpose(picture).convert("RGB")
            oriented.info.clear()
            for quality in (86, 72, 55):
                out = io.BytesIO()
                oriented.save(out, "JPEG", quality=quality)
                if out.tell() <= 1200 * 1024:
                    return base64.b64encode(out.getvalue()).decode("ascii")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidPhoto from exc
    raise InvalidPhoto


def signer():
    return Signer(current_app.secret_key, salt="aura-quote-photo-v1")


def signature(photo):
    return (
        signer().get_signature(photo.encode("ascii")).decode("ascii") if photo else ""
    )


def previous(conn, draft):
    # An unsaved preview round-trips only server-processed, authenticated bytes.
    preview = request.form.get("photo_preview")
    if preview:
        try:
            return (
                signer()
                .unsign(preview + "." + request.form.get("photo_signature", ""))
                .decode("ascii")
            )
        except (BadSignature, UnicodeError) as exc:
            raise InvalidPhoto from exc
    if draft:
        row = conn.execute(
            "SELECT draft FROM rule_sets WHERE id=?", (draft,)
        ).fetchone()
        if row:
            return json.loads(row[0]).get("photo", "")
    return ""
