import io

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image, ImageDraw

from inventory.services.image_service import (
    MAX_IMAGE_SIZE_BYTES,
    process_and_convert_to_webp,
    validate_image_file,
    validate_images_count,
)
from tests.helpers import make_test_image_file


class ImageServiceTests(TestCase):
    def test_convert_jpeg_to_webp_success(self):
        uploaded = make_test_image_file(name="vintage_jacket.jpg", size=(100, 100), color="blue", image_format="JPEG")
        webp_file = process_and_convert_to_webp(uploaded)

        self.assertTrue(webp_file.name.endswith(".webp"))
        self.assertTrue(webp_file.name.startswith("vintage_jacket_"))

        # Verify output is a real WebP image readable by Pillow
        with Image.open(webp_file) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertEqual(img.size, (100, 100))

    def test_convert_png_to_webp_preserves_dimensions(self):
        uploaded = make_test_image_file(
            name="shoes.png",
            size=(300, 200),
            color="green",
            image_format="PNG",
            content_type="image/png",
        )
        webp_file = process_and_convert_to_webp(uploaded)

        with Image.open(webp_file) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertEqual(img.size, (300, 200))

    def test_exceeds_size_limit_raises_validation_error(self):
        # Create dummy file > 10MB
        oversized = SimpleUploadedFile(
            "large_file.jpg",
            b"0" * (MAX_IMAGE_SIZE_BYTES + 1024),
            content_type="image/jpeg"
        )
        with self.assertRaises(ValidationError):
            validate_image_file(oversized)

    def test_corrupt_image_raises_validation_error(self):
        corrupt = SimpleUploadedFile(
            "fake.jpg",
            b"this is not a valid image stream",
            content_type="image/jpeg"
        )
        with self.assertRaises(ValidationError):
            validate_image_file(corrupt)

    def test_validate_images_count(self):
        valid_list = [f"file{i}.jpg" for i in range(10)]
        validate_images_count(valid_list)  # Should not raise

        invalid_list = [f"file{i}.jpg" for i in range(11)]
        with self.assertRaises(ValidationError):
            validate_images_count(invalid_list)

    def test_downscales_images_exceeding_2560px(self):
        uploaded = make_test_image_file(name="huge_landscape.jpg", size=(3000, 1500), color="blue", image_format="JPEG")
        webp_file = process_and_convert_to_webp(uploaded)

        with Image.open(webp_file) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertEqual(img.size, (2560, 1280))

    def test_supports_high_megapixels_mobile_camera_without_bomb_error(self):
        # 30 Megapixels image (6000 x 5000) simulates modern 48MP/50MP smartphone camera output
        # Previously failed when Image.MAX_IMAGE_PIXELS was 25_000_000
        uploaded = make_test_image_file(name="phone_camera_50mp.jpg", size=(6000, 5000), color="blue", image_format="JPEG")
        validate_image_file(uploaded)
        webp_file = process_and_convert_to_webp(uploaded)

        with Image.open(webp_file) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertEqual(img.size[0], 2560)
            self.assertEqual(img.size[1], round(5000 * 2560 / 6000))

    def test_convert_webp_input_to_webp_output_success(self):
        uploaded = make_test_image_file(
            name="client_compressed.webp",
            size=(800, 600),
            color="blue",
            image_format="WEBP",
            content_type="image/webp",
        )
        webp_file = process_and_convert_to_webp(uploaded)

        with Image.open(webp_file) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertEqual(img.size, (800, 600))

    def _make_raw_image(self, img, fmt, name, content_type, **save_kwargs):
        buf = io.BytesIO()
        img.save(buf, format=fmt, **save_kwargs)
        return SimpleUploadedFile(name, buf.getvalue(), content_type=content_type)

    def test_rejects_fully_transparent_webp(self):
        blank_webp = self._make_raw_image(
            Image.new("RGBA", (200, 200), (0, 0, 0, 0)),
            "WEBP",
            "blank_canvas.webp",
            "image/webp",
        )
        with self.assertRaises(ValidationError):
            validate_image_file(blank_webp)
        blank_webp.seek(0)
        with self.assertRaises(ValidationError):
            process_and_convert_to_webp(blank_webp)

    def test_rejects_fully_transparent_png(self):
        blank_png = self._make_raw_image(
            Image.new("RGBA", (150, 150), (0, 0, 0, 0)),
            "PNG",
            "blank_canvas.png",
            "image/png",
        )
        with self.assertRaises(ValidationError):
            validate_image_file(blank_png)

        # Palette mode P with single transparent palette index
        pal_img = Image.new("P", (80, 80), 0)
        pal_img.putpalette([0, 0, 0] + [255, 255, 255] * 255)
        blank_palette_png = self._make_raw_image(
            pal_img,
            "PNG",
            "blank_palette.png",
            "image/png",
            transparency=0,
        )
        with self.assertRaises(ValidationError):
            validate_image_file(blank_palette_png)

    def test_accepts_partially_transparent_png_and_preserves_visible_pixels(self):
        img = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rectangle([30, 30, 90, 90], fill=(20, 140, 220, 255))
        partial_png = self._make_raw_image(img, "PNG", "cutout.png", "image/png")

        webp_file = process_and_convert_to_webp(partial_png)
        with Image.open(webp_file) as out:
            self.assertEqual(out.format, "WEBP")
            self.assertEqual(out.size, (120, 120))
            self.assertEqual(out.mode, "RGBA")
            self.assertEqual(out.getpixel((60, 60))[3], 255)

    def test_opaque_rgba_converts_to_rgb_webp(self):
        opaque_rgba = self._make_raw_image(
            Image.new("RGBA", (100, 100), (200, 60, 40, 255)),
            "PNG",
            "opaque.png",
            "image/png",
        )
        webp_file = process_and_convert_to_webp(opaque_rgba)
        with Image.open(webp_file) as out:
            self.assertEqual(out.format, "WEBP")
            self.assertEqual(out.mode, "RGB")
            r, g, b = out.getpixel((50, 50))
            self.assertGreater(r, 180)
            self.assertLess(b, 80)

    def test_validate_image_file_rewinds_stream_after_alpha_check(self):
        valid_webp = self._make_raw_image(
            Image.new("RGBA", (80, 80), (40, 180, 90, 255)),
            "WEBP",
            "valid_stream.webp",
            "image/webp",
        )
        validate_image_file(valid_webp)
        self.assertEqual(valid_webp.tell(), 0)
        self.assertGreater(len(valid_webp.read()), 0)
