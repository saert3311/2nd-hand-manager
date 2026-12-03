import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.cache.backends.filebased import FileBasedCache
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from inventory.models import (
    META_PIXEL_CONFIG_CACHE_KEY,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    PlatformAnalyticsSettings,
)
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER
from inventory.services.marketing_service import (
    reset_ga4_settings_to_env,
    reset_meta_pixel_settings_to_env,
    resolve_ga4_config,
    resolve_meta_pixel_config,
    sanitize_ga4_measurement_id,
    update_ga4_settings,
    update_meta_pixel_settings,
)

User = get_user_model()


class GoogleAnalyticsConfigAndLandingEventsTests(TestCase):
    def setUp(self):
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)
        self.superuser = User.objects.create_superuser(
            username="ga4super@example.com",
            email="ga4super@example.com",
            password="StrongPass!123",
        )
        self.owner = User.objects.create_user(
            username="ga4owner@example.com",
            email="ga4owner@example.com",
            password="StrongPass!123",
        )
        self.owner_org = Organization.objects.create(
            name="GA4 Owner Shop",
            slug="ga4-owner-shop",
            owner=self.owner,
        )
        OrganizationMembership.objects.create(
            organization=self.owner_org,
            user=self.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )

    def tearDown(self):
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)

    def test_sanitize_ga4_measurement_id_enforces_format_and_normalizes_case(self):
        self.assertEqual(sanitize_ga4_measurement_id("  g-abc123def9 "), "G-ABC123DEF9")
        self.assertEqual(sanitize_ga4_measurement_id("G-123456"), "G-123456")
        self.assertEqual(sanitize_ga4_measurement_id("G-" + ("A1" * 10)), "G-" + ("A1" * 10))
        self.assertEqual(sanitize_ga4_measurement_id("UA-123456-1"), "")
        self.assertEqual(sanitize_ga4_measurement_id("GTM-PGBXBVXJ"), "")
        self.assertEqual(sanitize_ga4_measurement_id("G-12345"), "")
        self.assertEqual(sanitize_ga4_measurement_id("G-" + ("A" * 21)), "")
        self.assertEqual(sanitize_ga4_measurement_id("G-ABC123';alert(1)//"), "")
        self.assertEqual(sanitize_ga4_measurement_id("<script>"), "")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GA4_ENABLED=True,
        GA4_MEASUREMENT_ID="G-ENV1234567",
        META_PIXEL_ENABLED=False,
        META_PIXEL_ID="",
    )
    def test_env_fallback_multi_page_rendering_and_disable_toggle(self):
        landing_resp = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(landing_resp.status_code, 200)
        self.assertContains(landing_resp, "https://www.googletagmanager.com/gtag/js?id=G-ENV1234567")
        self.assertContains(landing_resp, "gtag('config', 'G-ENV1234567');")
        self.assertContains(landing_resp, "window.gtag('event', 'view_item'")
        self.assertContains(landing_resp, "window.gtag('event', 'generate_lead'")

        register_resp = self.client.get(reverse("inventory:register"))
        self.assertEqual(register_resp.status_code, 200)
        self.assertContains(register_resp, "https://www.googletagmanager.com/gtag/js?id=G-ENV1234567")

        session = self.client.session
        session["pending_verify_email"] = "ga4lead@example.com"
        session["fire_meta_complete_registration"] = True
        session.save()
        pending_resp = self.client.get(reverse("inventory:verify_email_pending"))
        self.assertEqual(pending_resp.status_code, 200)
        self.assertContains(pending_resp, "gtag('config', 'G-ENV1234567');")
        self.assertContains(pending_resp, "gtag('event', 'sign_up', { method: 'email' });")

        # Subsequent reload consumes one-shot sign_up event while keeping base page_view config
        pending_second = self.client.get(reverse("inventory:verify_email_pending"))
        self.assertContains(pending_second, "gtag('config', 'G-ENV1234567');")
        self.assertNotContains(pending_second, "gtag('event', 'sign_up'")

        # Authenticated workspace views must never emit GA4 landing tags
        self.client.force_login(self.owner)
        for url_name in ("inventory:dashboard", "inventory:intake"):
            ws_resp = self.client.get(reverse(url_name))
            self.assertEqual(ws_resp.status_code, 200)
            self.assertNotContains(ws_resp, "googletagmanager.com/gtag/js")
            self.assertNotContains(ws_resp, "G-ENV1234567")
        self.client.logout()

        # .env GA4_ENABLED=False suppresses GA4 markup across all acquisition pages
        with override_settings(GA4_ENABLED=False):
            for path in ("/", reverse("inventory:register"), reverse("inventory:verify_email_pending")):
                off_resp = self.client.get(path)
                self.assertEqual(off_resp.status_code, 200)
                self.assertNotContains(off_resp, "googletagmanager.com/gtag/js")
                self.assertNotContains(off_resp, "G-ENV1234567")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GA4_ENABLED=True,
        GA4_MEASUREMENT_ID="G-ENV1234567",
        META_PIXEL_ENABLED=True,
        META_PIXEL_ID="111222333444555",
    )
    def test_db_override_cache_invalidation_and_independent_reset(self):
        cfg_env = resolve_ga4_config()
        self.assertEqual(cfg_env["source"], "env")
        self.assertTrue(cfg_env["active"])
        self.assertEqual(cfg_env["measurement_id"], "G-ENV1234567")

        # Save both Meta Pixel & GA4 DB overrides; lowercase input is uppercased cleanly
        update_meta_pixel_settings(enabled=True, raw_pixel_id="999888777666555", user=self.superuser)
        update_ga4_settings(enabled=True, raw_measurement_id="g-dboverride99", user=self.superuser)

        cfg_db = resolve_ga4_config()
        self.assertEqual(cfg_db["source"], "platform_admin")
        self.assertTrue(cfg_db["active"])
        self.assertEqual(cfg_db["measurement_id"], "G-DBOVERRIDE99")

        # Warm shared cache serves both GA4 and Meta Pixel with 0 SQL queries
        with self.assertNumQueries(0):
            self.assertEqual(resolve_ga4_config()["measurement_id"], "G-DBOVERRIDE99")
            self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "999888777666555")

        # Direct ORM save() normalizes GA4 ID and invalidates cache
        solo = PlatformAnalyticsSettings.get_solo()
        solo.ga4_measurement_id = "  g-directorm77 "
        solo.save()
        self.assertEqual(resolve_ga4_config()["measurement_id"], "G-DIRECTORM77")

        # Resetting GA4 must NOT disturb Meta Pixel overrides
        reset_ga4_settings_to_env(user=self.superuser)
        self.assertEqual(resolve_ga4_config()["source"], "env")
        self.assertEqual(resolve_ga4_config()["measurement_id"], "G-ENV1234567")
        self.assertEqual(resolve_meta_pixel_config()["source"], "platform_admin")
        self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "999888777666555")

        # And resetting Meta Pixel must NOT disturb GA4 overrides
        update_ga4_settings(enabled=False, raw_measurement_id="G-KEEPME1234", user=self.superuser)
        reset_meta_pixel_settings_to_env(user=self.superuser)
        self.assertEqual(resolve_meta_pixel_config()["source"], "env")
        self.assertEqual(resolve_ga4_config()["source"], "platform_admin")
        self.assertFalse(resolve_ga4_config()["enabled"])
        self.assertEqual(resolve_ga4_config()["db_measurement_id"], "G-KEEPME1234")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GA4_ENABLED=True,
        GA4_MEASUREMENT_ID="",
    )
    def test_platform_admin_view_rbac_validation_localization_and_reset(self):
        update_url = reverse("inventory:platform_admin_update_ga4")
        dashboard_url = reverse("inventory:platform_admin_dashboard")

        # Non-superuser cannot POST
        self.client.force_login(self.owner)
        res_owner = self.client.post(
            update_url,
            {"ga4_measurement_id": "G-TEST555666", "ga4_enabled": "on"},
        )
        self.assertIn(res_owner.status_code, (302, 403))
        self.assertEqual(PlatformAnalyticsSettings.objects.count(), 0)

        # GET on POST-only endpoint returns 405
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(update_url).status_code, 405)

        # Enable without any Measurement ID surfaces info guidance
        res_empty_on = self.client.post(
            update_url,
            {"ga4_measurement_id": "", "ga4_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_empty_on.status_code, 200)
        self.assertContains(res_empty_on, "Add a Measurement ID")

        # Invalid GA4 ID rejected without persisting
        res_bad = self.client.post(
            update_url,
            {"ga4_measurement_id": "UA-123456-1", "ga4_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_bad.status_code, 200)
        self.assertContains(res_bad, "must start with &#x27;G-&#x27;")
        self.assertEqual(resolve_ga4_config()["measurement_id"], "")

        # Save valid ID (lowercase normalized) + enabled=on
        res_ok = self.client.post(
            update_url,
            {"ga4_measurement_id": "g-live123456", "ga4_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertContains(res_ok, "GA4: Active")
        self.assertContains(res_ok, "(G-LIVE123456)")

        # Subsequent invalid POST preserves existing valid Measurement ID
        res_bad_after = self.client.post(
            update_url,
            {"ga4_measurement_id": "GTM-INVALID1", "ga4_enabled": "on"},
            follow=True,
        )
        self.assertContains(res_bad_after, "must start with &#x27;G-&#x27;")
        self.assertEqual(resolve_ga4_config()["measurement_id"], "G-LIVE123456")

        # Anonymous landing visitor receives gtag.js live
        self.client.logout()
        anon_landing = self.client.get("/")
        self.assertContains(anon_landing, "https://www.googletagmanager.com/gtag/js?id=G-LIVE123456")
        self.assertContains(anon_landing, "gtag('config', 'G-LIVE123456');")

        # Superadmin toggles GA4 off and inspects Spanish localization
        self.client.force_login(self.superuser)
        res_disable = self.client.post(
            update_url,
            {"ga4_measurement_id": "G-LIVE123456"},
            follow=True,
        )
        self.assertEqual(res_disable.status_code, 200)
        self.assertContains(res_disable, "GA4: Disabled")

        dash_es = self.client.get(dashboard_url, HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(dash_es, "GA4: Desactivado")
        self.assertContains(dash_es, "Google Analytics (GA4) en Landing SaaS")
        self.assertContains(dash_es, "Guardar GA4")

        self.client.logout()
        anon_off = self.client.get("/")
        self.assertNotContains(anon_off, "googletagmanager.com/gtag/js")
        self.assertNotContains(anon_off, "G-LIVE123456")

        # Reset to .env clears DB overrides
        self.client.force_login(self.superuser)
        res_reset = self.client.post(update_url, {"action": "reset"}, follow=True)
        self.assertContains(res_reset, "GA4: Not configured")
        self.assertEqual(resolve_ga4_config()["source"], "unconfigured")

        # Django Admin exposes GA4 fields
        admin_resp = self.client.get(reverse("admin:inventory_platformanalyticssettings_changelist"))
        self.assertEqual(admin_resp.status_code, 200)

    @override_settings(
        ROOT_URLCONF="config.urls",
        IS_SAAS_MODE=False,
        APP_MODE="storefront",
        GA4_ENABLED=True,
        GA4_MEASUREMENT_ID="G-STOREBLOCK1",
    )
    def test_storefront_mode_suppresses_ga4_with_zero_queries(self):
        PlatformAnalyticsSettings.objects.create(
            singleton_key="default",
            ga4_enabled_override=True,
            ga4_measurement_id="G-STOREBLOCK2",
        )
        with self.assertNumQueries(0):
            cfg = resolve_ga4_config()
        self.assertFalse(cfg["enabled"])
        self.assertFalse(cfg["active"])
        self.assertEqual(cfg["measurement_id"], "")
        self.assertEqual(cfg["source"], "storefront_disabled")

        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "googletagmanager.com/gtag/js")
        self.assertNotContains(resp, "G-STOREBLOCK1")
        self.assertNotContains(resp, "G-STOREBLOCK2")

    def test_model_validator_rejects_invalid_ga4_id_and_service_validates(self):
        with self.assertRaises(ValidationError):
            update_ga4_settings(enabled=True, raw_measurement_id="UA-99999-1", user=self.superuser)

        obj = PlatformAnalyticsSettings.get_solo()
        obj.ga4_measurement_id = "  g-abc123def9 "
        obj.full_clean()
        self.assertEqual(obj.ga4_measurement_id, "G-ABC123DEF9")

        obj.ga4_measurement_id = "bad-id"
        with self.assertRaises(ValidationError):
            obj.full_clean()

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GA4_ENABLED=False,
        GA4_MEASUREMENT_ID="G-ENVDISABLED1",
    )
    def test_db_override_enables_ga4_when_env_disabled_and_sanitizes_unsanitized_reads(self):
        # 1. DB override enabled=True overrides .env GA4_ENABLED=False
        update_ga4_settings(enabled=True, raw_measurement_id="g-dbwinsover1", user=self.superuser)
        cfg = resolve_ga4_config()
        self.assertTrue(cfg["enabled"])
        self.assertTrue(cfg["active"])
        self.assertEqual(cfg["measurement_id"], "G-DBWINSOVER1")
        self.assertEqual(cfg["source"], "platform_admin")

        # 2. Direct DB/env injection bypassing clean()/forms is still stripped on read
        PlatformAnalyticsSettings.objects.filter(singleton_key="default").update(
            ga4_measurement_id="G-BAD';alert(1)//"
        )
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)
        with override_settings(GA4_MEASUREMENT_ID="G-BAD<script>"):
            sanitized_cfg = resolve_ga4_config()
            self.assertEqual(sanitized_cfg["measurement_id"], "")
            self.assertFalse(sanitized_cfg["active"])

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GA4_ENABLED=True,
        GA4_MEASUREMENT_ID="",
    )
    def test_anonymous_manager_and_assistant_blocked_and_file_cache_shared_across_workers(self):
        update_url = reverse("inventory:platform_admin_update_ga4")

        # Anonymous POST redirects to login without creating settings row
        self.assertEqual(self.client.post(update_url, {"ga4_measurement_id": "G-ANON123456"}).status_code, 302)

        mgr_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        asst_group, _ = Group.objects.get_or_create(name=ROLE_ASSISTANT)
        manager = User.objects.create_user(username="ga4mgr", email="ga4mgr@example.com", password="pw", is_staff=True)
        manager.groups.add(mgr_group)
        assistant = User.objects.create_user(username="ga4asst", email="ga4asst@example.com", password="pw")
        assistant.groups.add(asst_group)

        for non_super in (manager, assistant):
            self.client.force_login(non_super)
            res = self.client.post(update_url, {"ga4_measurement_id": "G-BLOCKED123", "ga4_enabled": "on"})
            self.assertIn(res.status_code, (302, 403))
        self.assertEqual(PlatformAnalyticsSettings.objects.count(), 0)

        # Shared FileBasedCache across separate worker cache instances invalidates cleanly
        with tempfile.TemporaryDirectory() as cache_dir, override_settings(
            CACHES={
                "default": {
                    "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
                    "LOCATION": cache_dir,
                }
            }
        ):
            worker_two_cache = FileBasedCache(cache_dir, {})
            update_ga4_settings(enabled=True, raw_measurement_id="G-WORKER1234", user=self.superuser)
            self.assertEqual(resolve_ga4_config()["measurement_id"], "G-WORKER1234")
            self.assertIsNotNone(worker_two_cache.get(META_PIXEL_CONFIG_CACHE_KEY))

            update_ga4_settings(enabled=False, raw_measurement_id="G-WORKER1234", user=self.superuser)
            self.assertIsNone(worker_two_cache.get(META_PIXEL_CONFIG_CACHE_KEY))
            self.assertFalse(resolve_ga4_config()["active"])
