import os
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from inventory.context_processors import build_info
from inventory.models import Organization, OrganizationMembership, OrganizationRole
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER
from inventory.services.version_service import clear_build_info_cache, get_build_info


class VersionServiceTestCase(TestCase):
    def setUp(self):
        clear_build_info_cache()

    def tearDown(self):
        clear_build_info_cache()

    def test_build_info_from_environment_variables(self):
        with patch.dict(
            os.environ,
            {
                "APP_BUILD_TIME": "2026-10-19 18:30 UTC",
                "APP_BUILD_COMMIT": "abc1234567890",
                "APP_VERSION": "2.4.0",
                "APP_ENV": "production",
            },
        ):
            clear_build_info_cache()
            info = get_build_info()
            self.assertEqual(info["build_time"], "2026-10-19 18:30 UTC")
            self.assertEqual(info["commit_short"], "abc1234")
            self.assertEqual(info["version"], "2.4.0")
            self.assertEqual(info["environment"], "production")
            self.assertEqual(info["environment_badge"], "PROD")
            self.assertIn("bg-emerald-100", info["badge_css"])
            self.assertEqual(info["formatted_display"], "2026-10-19 18:30 UTC (abc1234)")

    def test_build_info_from_file_fallback(self, tmp_path=None):
        test_dir = Path("tmp_test_build_info")
        test_dir.mkdir(exist_ok=True)
        date_file = test_dir / "build_date.txt"
        commit_file = test_dir / "build_commit.txt"
        date_file.write_text("2026-10-19 15:00 UTC\n", encoding="utf-8")
        commit_file.write_text("fedcba987654\n", encoding="utf-8")

        try:
            with patch.dict(os.environ, {"APP_BUILD_TIME": "", "APP_BUILD_COMMIT": ""}, clear=True):
                with override_settings(BASE_DIR=test_dir, APP_BUILD_TIME="", APP_BUILD_COMMIT=""):
                    clear_build_info_cache()
                    info = get_build_info()
                    self.assertEqual(info["build_time"], "2026-10-19 15:00 UTC")
                    self.assertEqual(info["commit_short"], "fedcba9")
                    self.assertTrue(info["is_docker"])
        finally:
            if date_file.exists():
                date_file.unlink()
            if commit_file.exists():
                commit_file.unlink()
            if test_dir.exists():
                test_dir.rmdir()

    def test_build_info_git_fallback(self):
        # In this repository, .git exists
        with patch.dict(os.environ, {"APP_BUILD_TIME": "", "APP_BUILD_COMMIT": ""}):
            with override_settings(APP_BUILD_TIME="", APP_BUILD_COMMIT=""):
                clear_build_info_cache()
                info = get_build_info()
                # Should resolve either from git or local fallback without crashing
                self.assertTrue(bool(info["build_time"]))
                self.assertTrue(bool(info["commit_short"]))
                self.assertIn(info["environment_badge"], ["DEV", "STAGING", "PROD"])

    def test_build_info_staging_environment(self):
        with patch.dict(os.environ, {"APP_ENV": "staging"}):
            clear_build_info_cache()
            info = get_build_info()
            self.assertEqual(info["environment"], "staging")
            self.assertEqual(info["environment_badge"], "STAGING")
            self.assertIn("bg-amber-100", info["badge_css"])

    def test_build_info_graceful_missing_fallback(self):
        with patch.dict(os.environ, {"APP_BUILD_TIME": "", "APP_BUILD_COMMIT": "", "APP_ENV": ""}):
            with override_settings(
                BASE_DIR=Path("non_existent_dir_for_test"),
                DEBUG=True,
                APP_BUILD_TIME="",
                APP_BUILD_COMMIT="",
                APP_ENV="",
            ):
                with patch("inventory.services.version_service._get_git_output", return_value=None):
                    clear_build_info_cache()
                    info = get_build_info()
                    self.assertEqual(info["build_time"], "Local Dev")
                    self.assertIsNone(info["commit_short"])
                    self.assertEqual(info["environment_badge"], "DEV")

    def test_context_processor(self):
        client = Client()
        response = client.get(reverse("inventory:login"))
        self.assertIsNone(response.context["build_info"])
        self.assertIsNone(build_info(response.wsgi_request)["build_info"])

        staff_user = User.objects.create_user(
            username="ctx_staff_non_super",
            password="TestPassword123!",
            is_staff=True,
            is_superuser=False,
        )
        client.force_login(staff_user)
        staff_resp = client.get(reverse("inventory:dashboard"))
        self.assertIsNone(staff_resp.context["build_info"])
        self.assertIsNone(build_info(staff_resp.wsgi_request)["build_info"])

        superuser = User.objects.create_superuser(
            username="ctx_superadmin",
            email="ctx_superadmin@example.com",
            password="TestPassword123!",
        )
        client.force_login(superuser)
        super_resp = client.get(reverse("inventory:dashboard"))
        info = super_resp.context["build_info"]
        self.assertIsNotNone(info)
        self.assertIn("build_time", info)
        self.assertIn("environment_badge", info)
        self.assertIsNotNone(build_info(super_resp.wsgi_request)["build_info"])


class FooterTemplateRenderingTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        manager_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        assistant_group, _ = Group.objects.get_or_create(name=ROLE_ASSISTANT)

        cls.staff_manager = User.objects.create_user(
            username="manager_build_test",
            password="TestPassword123!",
            is_staff=True,
            is_superuser=False,
        )
        cls.staff_manager.groups.add(manager_group)

        cls.assistant = User.objects.create_user(
            username="assistant_build_test",
            password="TestPassword123!",
            is_staff=False,
            is_superuser=False,
        )
        cls.assistant.groups.add(assistant_group)

        cls.tenant_owner = User.objects.create_user(
            username="owner_build_test@example.com",
            email="owner_build_test@example.com",
            password="TestPassword123!",
            is_staff=False,
            is_superuser=False,
        )
        cls.owner_org = Organization.objects.create(
            name="Footer Owner Shop",
            slug="footer-owner-shop",
            owner=cls.tenant_owner,
        )
        OrganizationMembership.objects.create(
            organization=cls.owner_org,
            user=cls.tenant_owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        OrganizationMembership.objects.create(
            organization=cls.owner_org,
            user=cls.assistant,
            role=OrganizationRole.ASSISTANT,
            is_active=True,
        )

        cls.superadmin = User.objects.create_superuser(
            username="super_build_test@example.com",
            email="super_build_test@example.com",
            password="TestPassword123!",
        )
        cls.superadmin.groups.add(manager_group)

    def setUp(self):
        clear_build_info_cache()

    def tearDown(self):
        clear_build_info_cache()

    def _assert_clean_copyright_only(self, content: str, expected_brand: str = "Rápido Pack"):
        year_str = str(timezone.now().year)
        self.assertIn('id="footer-copyright"', content)
        self.assertIn(f"{year_str} {expected_brand}.", content)
        self.assertNotIn('id="footer-build-time"', content)
        self.assertNotIn('id="footer-build-sha"', content)
        self.assertNotIn('id="footer-build-env"', content)
        self.assertNotIn('id="footer-app-mode"', content)
        self.assertNotIn("Powered by Django", content)
        self.assertNotIn("2026-10-19 18:30 UTC", content)

    def test_footer_hides_build_info_and_shows_copyright_on_login_screen(self):
        with patch.dict(
            os.environ,
            {
                "APP_BUILD_TIME": "2026-10-19 18:30 UTC",
                "APP_BUILD_COMMIT": "9d931b9",
                "APP_ENV": "production",
            },
        ):
            clear_build_info_cache()
            response = self.client.get(reverse("inventory:login"), headers={"Accept-Language": "en"})
            self.assertEqual(response.status_code, 200)
            content = response.content.decode("utf-8")
            self._assert_clean_copyright_only(content)
            self.assertIn("All rights reserved.", content)
            self.assertNotIn("9d931b9", content)

    def test_footer_hides_build_info_for_all_non_superusers(self):
        with patch.dict(
            os.environ,
            {
                "APP_BUILD_TIME": "2026-10-19 18:30 UTC",
                "APP_BUILD_COMMIT": "f78d80c",
                "APP_ENV": "staging",
            },
        ):
            clear_build_info_cache()
            for actor, url_name in (
                (self.assistant, "inventory:intake"),
                (self.tenant_owner, "inventory:account_dashboard"),
                (self.staff_manager, "inventory:dashboard"),
            ):
                self.client.force_login(actor)
                response = self.client.get(reverse(url_name), headers={"Accept-Language": "en"})
                self.assertEqual(response.status_code, 200)
                content = response.content.decode("utf-8")
                self._assert_clean_copyright_only(content)
                self.assertNotIn("f78d80c", content)

    def test_footer_renders_build_info_and_copyright_for_superadmin(self):
        self.client.force_login(self.superadmin)
        with patch.dict(
            os.environ,
            {
                "APP_BUILD_TIME": "2026-10-19 18:30 UTC",
                "APP_BUILD_COMMIT": "f78d80c",
                "APP_ENV": "staging",
            },
        ):
            clear_build_info_cache()
            response = self.client.get(reverse("inventory:dashboard"), headers={"Accept-Language": "en"})
            self.assertEqual(response.status_code, 200)
            content = response.content.decode("utf-8")
            self.assertIn('id="footer-copyright"', content)
            self.assertIn("All rights reserved.", content)
            self.assertIn('id="footer-build-time"', content)
            self.assertIn("2026-10-19 18:30 UTC", content)
            self.assertIn('id="footer-build-sha"', content)
            self.assertIn("f78d80c", content)
            self.assertIn('id="footer-build-env"', content)
            self.assertIn("STAGING", content)

    def test_footer_spanish_localization(self):
        self.client.force_login(self.superadmin)
        with patch.dict(
            os.environ,
            {
                "APP_BUILD_TIME": "2026-10-19 18:30 UTC",
                "APP_BUILD_COMMIT": "f78d80c",
                "APP_ENV": "production",
            },
        ):
            clear_build_info_cache()
            response = self.client.get(
                reverse("inventory:dashboard"),
                headers={"Accept-Language": "es"},
            )
            self.assertEqual(response.status_code, 200)
            content = response.content.decode("utf-8")
            self.assertIn("Todos los derechos reservados.", content)
            self.assertIn("Compilación:", content)
            self.assertIn("Commit:", content)

    def test_footer_and_account_menu_app_mode_indicators_en_and_es(self):
        with patch.dict(
            os.environ,
            {
                "APP_BUILD_TIME": "2026-10-19 18:30 UTC",
                "APP_BUILD_COMMIT": "f78d80c",
                "APP_ENV": "staging",
            },
        ):
            clear_build_info_cache()

            # 1. Storefront mode: superadmin sees STORE pill; staff see Local Storefront / Tienda Local
            with override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront"):
                self.client.force_login(self.superadmin)
                resp_store_en = self.client.get(reverse("inventory:dashboard"), headers={"Accept-Language": "en"})
                html_store_en = resp_store_en.content.decode("utf-8")
                self.assertIn('id="footer-app-mode"', html_store_en)
                self.assertIn("STORE", html_store_en)
                self.assertIn('id="desktop-account-mode"', html_store_en)
                self.assertIn("Local Storefront", html_store_en)
                self.assertIn('id="mobile-account-mode"', html_store_en)

                resp_store_es = self.client.get(reverse("inventory:dashboard"), headers={"Accept-Language": "es"})
                self.assertIn("Tienda Local", resp_store_es.content.decode("utf-8"))

            # 2. SaaS mode: superadmin sees SAAS pill; tenant owner sees Cloud Workspace / Espacio Cloud + org name
            with override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, APP_MODE="saas"):
                self.client.force_login(self.superadmin)
                resp_saas_super = self.client.get(reverse("inventory:dashboard"), headers={"Accept-Language": "en"})
                html_saas_super = resp_saas_super.content.decode("utf-8")
                self.assertIn('id="footer-app-mode"', html_saas_super)
                self.assertIn("SAAS", html_saas_super)
                self.assertIn('id="desktop-account-mode"', html_saas_super)
                self.assertIn('id="mobile-account-mode"', html_saas_super)
                self.assertIn("Cloud Workspace", html_saas_super)

                with (
                    patch("inventory.middleware.resolve_user_organization", return_value=(None, None)),
                    patch("inventory.context_processors.resolve_user_organization", return_value=(None, None)),
                ):
                    resp_no_org = self.client.get(
                        reverse("inventory:platform_admin_plans"),
                        headers={"Accept-Language": "en"},
                    )
                    self.assertEqual(resp_no_org.status_code, 200)
                    html_no_org = resp_no_org.content.decode("utf-8")
                    self.assertIn('id="desktop-account-mode"', html_no_org)
                    self.assertIn("Cloud Workspace", html_no_org)
                    self.assertNotIn("Cloud Workspace ·", html_no_org)

                self.client.force_login(self.tenant_owner)
                resp_saas_owner_en = self.client.get(
                    reverse("inventory:account_dashboard"),
                    headers={"Accept-Language": "en"},
                )
                html_owner_en = resp_saas_owner_en.content.decode("utf-8")
                self.assertNotIn('id="footer-app-mode"', html_owner_en)
                self.assertIn('id="desktop-account-mode"', html_owner_en)
                self.assertIn('id="mobile-account-mode"', html_owner_en)
                self.assertIn("Cloud Workspace", html_owner_en)
                self.assertIn("Footer Owner Shop", html_owner_en)

                resp_saas_owner_es = self.client.get(
                    reverse("inventory:account_dashboard"),
                    headers={"Accept-Language": "es"},
                )
                html_owner_es = resp_saas_owner_es.content.decode("utf-8")
                self.assertIn("Espacio Cloud", html_owner_es)
                self.assertIn("Footer Owner Shop", html_owner_es)
