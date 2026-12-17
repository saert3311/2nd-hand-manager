from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.urls import reverse
from PIL import Image, ImageDraw

from tests.helpers import (
    create_user_with_group,
    get_test_artifact_dir,
    goto_authenticated,
    login_in_browser,
    open_browser_page,
    start_shared_browser,
)


@override_settings(TURNSTILE_ENABLED=False)
class BrowserImageOptimizerTests(StaticLiveServerTestCase):
    """Browser behavioral tests for window.InventoryImageOptimizer and fallback resilience."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._browser = start_shared_browser(cls)
        cls._artifact_dir = get_test_artifact_dir(cls)

        cls.std_path = cls._artifact_dir / "std_sample.jpg"
        std_img = Image.new("RGB", (800, 1000), (220, 40, 40))
        ImageDraw.Draw(std_img).rectangle([150, 150, 650, 850], fill=(30, 140, 220))
        std_img.save(cls.std_path, "JPEG", quality=90)

        cls.exif6_path = cls._artifact_dir / "exif6_sample.jpg"
        exif_img = Image.new("RGB", (3200, 2400), (40, 180, 90))
        ImageDraw.Draw(exif_img).rectangle([400, 400, 2800, 2000], fill=(240, 160, 30))
        exif = exif_img.getexif()
        exif[274] = 6
        exif_img.save(cls.exif6_path, "JPEG", quality=85, exif=exif)

    def setUp(self):
        super().setUp()
        self.user = create_user_with_group(
            "img_opt_manager",
            password="password123",
            group_name="managers",
            is_staff=True,
        )

    def _open_intake(self, page):
        login_in_browser(
            page,
            self.live_server_url,
            self.user.username,
            password="password123",
            expected_url_pattern="**/dashboard/**",
        )
        goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:intake')}")
        page.wait_for_function("() => Boolean(window.InventoryImageOptimizer)", timeout=10000)

    def test_standard_and_exif6_compression_produce_opaque_webp(self):
        with open_browser_page(self._browser, self) as (_ctx, page):
            self._open_intake(page)
            page.set_input_files("#imageInput", [str(self.std_path), str(self.exif6_path)])
            page.wait_for_function(
                '() => document.querySelectorAll("#previewGrid img").length === 2',
                timeout=15000,
            )
            results = page.evaluate("""async () => {
                const out = [];
                for (const f of selectedFiles) {
                    const bmp = await createImageBitmap(f);
                    const c = document.createElement('canvas');
                    c.width = 16;
                    c.height = 16;
                    const ctx = c.getContext('2d', { willReadFrequently: true });
                    ctx.drawImage(bmp, 0, 0, 16, 16);
                    const d = ctx.getImageData(0, 0, 16, 16).data;
                    let minAlpha = 255;
                    for (let i = 3; i < d.length; i += 4) minAlpha = Math.min(minAlpha, d[i]);
                    const w = bmp.width;
                    const h = bmp.height;
                    bmp.close();
                    out.push({ name: f.name, type: f.type, w, h, minAlpha });
                }
                return out;
            }""")
            self.assertEqual(len(results), 2)
            for item in results:
                self.assertEqual(item["minAlpha"], 255)
                self.assertEqual(item["type"], "image/webp")
                self.assertTrue(item["name"].endswith("_opt.webp"))
            # EXIF orientation 6 swaps 3200x2400 -> 1920x2560
            self.assertEqual((results[1]["w"], results[1]["h"]), (1920, 2560))

    def test_strategy1_blank_bitmap_falls_back_to_strategy2_opaque_webp(self):
        with open_browser_page(self._browser, self) as (_ctx, page):
            self._open_intake(page)
            page.evaluate("""() => {
                window.__origCreateImageBitmap = window.createImageBitmap;
                window.createImageBitmap = async (src, opts) => {
                    if (src instanceof File) {
                        const c = document.createElement('canvas');
                        c.width = 80;
                        c.height = 80;
                        return await window.__origCreateImageBitmap(c);
                    }
                    return await window.__origCreateImageBitmap(src, opts);
                };
            }""")
            page.set_input_files("#imageInput", [str(self.std_path)])
            page.wait_for_function(
                '() => document.querySelectorAll("#previewGrid img").length === 1',
                timeout=15000,
            )
            res = page.evaluate("""async () => {
                const f = selectedFiles[0];
                const bmp = await window.__origCreateImageBitmap(f);
                const c = document.createElement('canvas');
                c.width = 16;
                c.height = 16;
                const ctx = c.getContext('2d', { willReadFrequently: true });
                ctx.drawImage(bmp, 0, 0, 16, 16);
                const d = ctx.getImageData(0, 0, 16, 16).data;
                let minAlpha = 255;
                for (let i = 3; i < d.length; i += 4) minAlpha = Math.min(minAlpha, d[i]);
                bmp.close();
                return { name: f.name, type: f.type, minAlpha };
            }""")
            self.assertEqual(res["minAlpha"], 255)
            self.assertTrue(res["name"].endswith("_opt.webp"))

    def test_both_canvas_strategies_blank_falls_back_to_original_file(self):
        with open_browser_page(self._browser, self) as (_ctx, page):
            self._open_intake(page)
            page.evaluate("""() => {
                const origGetContext = HTMLCanvasElement.prototype.getContext;
                HTMLCanvasElement.prototype.getContext = function(type, opts) {
                    const ctx = origGetContext.call(this, type, opts);
                    if (ctx && type === '2d' && this.width > 16) {
                        ctx.drawImage = function() {};
                    }
                    return ctx;
                };
            }""")
            page.set_input_files("#imageInput", [str(self.std_path)])
            page.wait_for_function(
                '() => document.querySelectorAll("#previewGrid img").length === 1',
                timeout=15000,
            )
            res = page.evaluate("""() => {
                const f = selectedFiles[0];
                return { name: f.name, size: f.size };
            }""")
            self.assertEqual(res["name"], "std_sample.jpg")
            self.assertEqual(res["size"], self.std_path.stat().st_size)

    def test_blank_crop_rejected_and_probe_context_null_fails_open(self):
        with open_browser_page(self._browser, self) as (_ctx, page):
            self._open_intake(page)
            res = page.evaluate("""async () => {
                const blank = document.createElement('canvas');
                blank.width = 120;
                blank.height = 120;
                const blankCropResult = await window.InventoryImageOptimizer.exportCroppedCanvas(blank, 0.82);

                const origGetContext = HTMLCanvasElement.prototype.getContext;
                HTMLCanvasElement.prototype.getContext = function(type, opts) {
                    if (type === '2d' && this.width === 16 && this.height === 16) {
                        return null;
                    }
                    return origGetContext.call(this, type, opts);
                };
                const probeTestCanvas = document.createElement('canvas');
                probeTestCanvas.width = 100;
                probeTestCanvas.height = 100;
                const failOpenResult = window.InventoryImageOptimizer.isCanvasBlankTransparent(probeTestCanvas);
                HTMLCanvasElement.prototype.getContext = origGetContext;

                return { blankCropResult, failOpenResult };
            }""")
            self.assertIsNone(res["blankCropResult"])
            self.assertFalse(res["failOpenResult"])
