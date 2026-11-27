import json
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from inventory.models import Product
from tests.helpers import create_role_users

User = get_user_model()


class RapidoPackBrandAssetsTests(TestCase):
    """Verify transparent UI logos and full favicon/PWA icon suite."""

    def test_transparent_logos_and_favicon_dimensions(self):
        static_root = Path(settings.BASE_DIR) / "inventory" / "static" / "inventory"
        logo_mark = static_root / "img" / "logo-mark.png"
        logo_full = static_root / "img" / "logo-full.png"
        self.assertTrue(logo_mark.exists())
        self.assertTrue(logo_full.exists())

        for logo_path in (logo_mark, logo_full):
            with Image.open(logo_path) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.mode, "RGBA")
                self.assertEqual(img.getpixel((0, 0))[3], 0)

        icons_dir = static_root / "icons"
        expected_pngs = {
            "favicon-32x32.png": (32, 32),
            "apple-touch-icon.png": (180, 180),
            "icon-192.png": (192, 192),
            "icon-512.png": (512, 512),
        }
        for filename, dims in expected_pngs.items():
            icon_path = icons_dir / filename
            self.assertTrue(icon_path.exists(), f"Missing {filename}")
            with Image.open(icon_path) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.size, dims)

        favicon_ico = icons_dir / "favicon.ico"
        self.assertTrue(favicon_ico.exists())
        with Image.open(favicon_ico) as ico:
            self.assertEqual(ico.format, "ICO")


class RapidoPackBrandSurfaceTests(TestCase):
    """Verify logos, favicons, palette tokens, and storefront isolation."""

    @classmethod
    def setUpTestData(cls):
        cls.manager, cls.assistant = create_role_users(prefix="brand")
        cls.manager.is_staff = True
        cls.manager.save(update_fields=["is_staff"])
        cls.superadmin = User.objects.create_superuser(
            username="brand_superadmin",
            email="super@rapidopack.es",
            password="BrandPass!12345",
        )
        cls.product = Product.objects.create(
            raw_note="Brand smoke item",
            ai_title="Brand Test Drill",
            created_by=cls.manager,
        )

    @override_settings(IS_SAAS_MODE=True, APP_MODE="saas", ROOT_URLCONF="config.urls_saas")
    def test_saas_landing_and_auth_render_logos_favicons_and_palette(self):
        landing_resp = self.client.get("/")
        self.assertEqual(landing_resp.status_code, 200)
        landing_html = landing_resp.content.decode("utf-8")
        for expected in (
            "inventory/img/logo-full.png",
            "inventory/img/logo-mark.png",
            "inventory/icons/favicon.ico",
            "inventory/icons/favicon-32x32.png",
            "inventory/icons/apple-touch-icon.png",
            'name="theme-color" content="#0D1B3E"',
            "#3FE8A3",
            "#12B3B0",
            "#0D1B3E",
            "#F7FAFC",
            "#4A5568",
        ):
            self.assertIn(expected, landing_html)

        for route_name in ("inventory:login", "inventory:register", "inventory:password_reset"):
            resp = self.client.get(reverse(route_name))
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode("utf-8")
            self.assertIn("inventory/img/logo-full.png", html)
            self.assertIn("inventory/icons/favicon.ico", html)
            self.assertIn("#3FE8A3", html)
            self.assertIn("#0D1B3E", html)

    def test_internal_workspace_and_platform_admin_render_brand_identity(self):
        self.client.force_login(self.superadmin)
        for url in (
            reverse("inventory:dashboard"),
            reverse("inventory:intake"),
            reverse("inventory:pallets"),
            reverse("inventory:product_detail", kwargs={"pk": self.product.pk}),
            reverse("inventory:platform_admin_dashboard"),
            reverse("inventory:platform_admin_plans"),
        ):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Unexpected status for {url}")
            html = resp.content.decode("utf-8")
            self.assertIn("inventory/img/logo-full.png", html)
            self.assertIn("inventory/img/logo-mark.png", html)
            self.assertIn("inventory/icons/favicon-32x32.png", html)
            self.assertIn("#0D1B3E", html)
            self.assertIn("#3FE8A3", html)

        manifest_resp = self.client.get(reverse("inventory:manifest"))
        self.assertEqual(manifest_resp.status_code, 200)
        manifest = json.loads(manifest_resp.content.decode("utf-8"))
        self.assertEqual(manifest["short_name"], "Rápido Pack")
        self.assertEqual(manifest["theme_color"], "#0D1B3E")
        self.assertEqual(manifest["background_color"], "#F7FAFC")

        self.client.logout()
        admin_login_resp = self.client.get(reverse("admin:login"))
        self.assertEqual(admin_login_resp.status_code, 200)
        admin_html = admin_login_resp.content.decode("utf-8")
        self.assertIn("inventory/img/logo-mark.png", admin_html)
        self.assertIn("#0D1B3E", admin_html)
        self.assertIn("#3FE8A3", admin_html)

    @override_settings(IS_SAAS_MODE=False, APP_MODE="storefront", ROOT_URLCONF="config.urls")
    def test_storefront_remains_completely_isolated(self):
        resp = self.client.get(reverse("storefront:catalog"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertNotIn("inventory/img/logo-full.png", html)
        self.assertNotIn("inventory/icons/favicon-32x32.png", html)
        self.assertNotIn("inventory/icons/icon-192.png", html)

    @override_settings(IS_SAAS_MODE=True, APP_MODE="saas", ROOT_URLCONF="config.urls_saas")
    def test_mint_cta_never_uses_white_text_and_footer_logo_uses_light_pill(self):
        pages = [self.client.get("/").content.decode("utf-8")]
        self.client.force_login(self.superadmin)
        for url in (
            reverse("inventory:dashboard"),
            reverse("inventory:intake"),
            reverse("inventory:pallets"),
            reverse("inventory:product_detail", kwargs={"pk": self.product.pk}),
            reverse("inventory:platform_admin_dashboard"),
            reverse("inventory:platform_admin_plans"),
        ):
            pages.append(self.client.get(url).content.decode("utf-8"))

        for html in pages:
            for class_attr in re.findall(r'class=["\']([^"\']*)["\']', html):
                if "bg-[#3FE8A3]" in class_attr:
                    self.assertNotIn("text-white", class_attr, f"White text on Mint CTA: {class_attr}")

        footer_match = re.search(r"<footer[^>]*>(.*?)</footer>", pages[0], flags=re.DOTALL)
        self.assertIsNotNone(footer_match)
        self.assertIn("bg-white", footer_match.group(1))
        self.assertIn("logo-full.png", footer_match.group(1))
