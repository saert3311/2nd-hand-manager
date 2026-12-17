import io
import uuid
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.translation import gettext as _
from PIL import Image, ImageOps

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_IMAGES_PER_PRODUCT = 10
DEFAULT_WEBP_QUALITY = 82
MAX_DIMENSION = 2560
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "TIFF", "BMP", "MPO"}
ALPHA_CAPABLE_FORMATS = {"PNG", "WEBP", "GIF", "TIFF"}

# Protect against decompression bomb (pixel flood) DoS attacks while supporting high-res 50MP mobile cameras
Image.MAX_IMAGE_PIXELS = 100_000_000


def _is_fully_transparent(img: Image.Image) -> bool:
    """
    Returns True if an image has an alpha/transparency channel whose pixels are
    100% transparent (max alpha == 0), indicating a blank canvas export.
    """
    has_alpha_band = "A" in img.getbands()
    has_palette_transparency = img.mode == "P" and "transparency" in img.info
    if not has_alpha_band and not has_palette_transparency:
        return False

    alpha_channel = img.getchannel("A") if has_alpha_band else img.convert("RGBA").getchannel("A")
    _, max_alpha = alpha_channel.getextrema()
    return max_alpha == 0


def _blank_image_error(filename: str) -> ValidationError:
    return ValidationError(
        _("Image '%(filename)s' appears completely blank or transparent. Please try uploading the photo again.")
        % {"filename": filename}
    )


def validate_image_file(uploaded_file):
    """
    Validates that the uploaded file is within the 10MB limit, is non-empty, and is a readable image.
    Verifies MIME/format against allowed image formats and prevents decompression bombs.
    """
    filename = getattr(uploaded_file, "name", "image")
    file_size = getattr(uploaded_file, "size", 0)

    if file_size <= 0:
        raise ValidationError(
            _("Image '%(filename)s' is empty (0 bytes).")
            % {"filename": filename}
        )

    if file_size > MAX_IMAGE_SIZE_BYTES:
        raise ValidationError(
            _("Image '%(filename)s' exceeds the 10MB limit (%(size).1fMB).")
            % {"filename": filename, "size": file_size / (1024 * 1024)}
        )

    # Verify that Pillow can read the image header and format
    current_pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    try:
        img = Image.open(uploaded_file)
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise ValidationError(
                _("Image format '%(format)s' is not supported. Please upload JPEG, PNG, or WebP.")
                % {"format": fmt or "unknown"}
            )
        img.verify()
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(current_pos)

        if fmt in ALPHA_CAPABLE_FORMATS:
            with Image.open(uploaded_file) as check_img:
                if _is_fully_transparent(check_img):
                    raise _blank_image_error(filename)
    except Image.DecompressionBombError as dbe:
        raise ValidationError(
            _("File '%(filename)s' is too large in pixel dimensions (possible decompression bomb).")
            % {"filename": filename}
        ) from dbe
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError(
            _("File '%(filename)s' is not a valid or readable image.")
            % {"filename": filename}
        ) from exc
    finally:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(current_pos)


def validate_images_count(images_list):
    """
    Validates that the total number of images does not exceed 10.
    """
    if len(images_list) > MAX_IMAGES_PER_PRODUCT:
        raise ValidationError(
            _("You can upload a maximum of %(max)d images per product. Received %(count)d.")
            % {"max": MAX_IMAGES_PER_PRODUCT, "count": len(images_list)}
        )



def process_and_convert_to_webp(uploaded_file, quality=DEFAULT_WEBP_QUALITY, max_dimension=MAX_DIMENSION) -> ContentFile:
    """
    Processes an uploaded image:
    1. Reads image into Pillow.
    2. Corrects orientation based on EXIF transpose.
    3. Resizes down if larger than max_dimension while maintaining aspect ratio.
    4. Converts to WebP format.
    5. Returns a Django ContentFile with a sanitized .webp filename.
    """
    validate_image_file(uploaded_file)

    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)

    filename = getattr(uploaded_file, "name", "img")

    try:
        with Image.open(uploaded_file) as img:
            # Correct mobile camera orientation
            try:
                img = ImageOps.exif_transpose(img)
            except Exception:
                pass  # Fall back if no EXIF or transpose error

            if _is_fully_transparent(img):
                raise _blank_image_error(filename)

            # Strip redundant opaque alpha channel or convert unsupported color modes for WebP
            if img.mode == "RGBA":
                min_alpha, _ = img.getchannel("A").getextrema()
                if min_alpha == 255:
                    img = img.convert("RGB")
            elif img.mode != "RGB":
                img = img.convert("RGB")

            # Downscale if image is excessively large
            width, height = img.size
            if width > max_dimension or height > max_dimension:
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

            # Save to in-memory WebP buffer
            buffer = io.BytesIO()
            img.save(buffer, format="WEBP", quality=quality, method=4)
            buffer.seek(0)

            # Derive clean .webp filename stripped of path traversal characters
            original_stem = Path(filename).stem if filename else "img"
            clean_stem = "".join(c for c in original_stem if c.isalnum() or c in ("-", "_"))[:30]
            if not clean_stem:
                clean_stem = "img"
            webp_filename = f"{clean_stem}_{uuid.uuid4().hex[:8]}.webp"

            return ContentFile(buffer.getvalue(), name=webp_filename)
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError(
            _("Failed to process image '%(filename)s': %(error)s")
            % {"filename": filename, "error": exc}
        ) from exc
