from django.contrib.auth import get_user_model
from django.core.cache import cache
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
from inventory.services.marketing_service import (
    reset_meta_pixel_settings_to_env,
    resolve_meta_pixel_config,
    sanitize_meta_pixel_id,
    update_meta_pixel_settings,
)

User = get_user_model()


class MetaPixelConfigAndLandingEventsTests(TestCase):
    def setUp(self):
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)
        self.superuser = User.objects.create_superuser(
            username="superadmin@example.com",
            email="superadmin@example.com",
            password="StrongPass!123",
        )
        self.owner = User.objects.create_user(
            username="tenantowner@example.com",
            email="tenantowner@example.com",
            password="StrongPass!123",
        )
        self.owner_org = Organization.objects.create(
            name="Owner Shop",
            slug="owner-shop",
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

    def test_sanitize_meta_pixel_id_enforces_numeric_boundaries(self):
        self.assertEqual(sanitize_meta_pixel_id("  123456789012345 "), "123456789012345")
        self.assertEqual(sanitize_meta_pixel_id("12345"), "12345")
        self.assertEqual(sanitize_meta_pixel_id("1234"), "")
        self.assertEqual(sanitize_meta_pixel_id("1" * 26), "")
        self.assertEqual(sanitize_meta_pixel_id("12345';alert(1)//"), "")
        self.assertEqual(sanitize_meta_pixel_id("<script>"), "")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        META_PIXEL_ENABLED=True,
        META_PIXEL_ID="111222333444555",
    )
    def test_env_fallback_and_enable_disable_toggle_live_on_landing(self):
        # 1. Active by default when META_PIXEL_ENABLED=True and valid META_PIXEL_ID set
        landing_resp = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(landing_resp.status_code, 200)
        self.assertContains(landing_resp, "fbq('init', '111222333444555')")
        self.assertContains(landing_resp, "fbq('track', 'PageView')")
        self.assertContains(landing_resp, "fbq('track', 'ViewContent'")
        self.assertContains(landing_resp, "fbq('track', 'Lead'")
        self.assertContains(landing_resp, 'data-meta-cta="hero_start_trial"')
        self.assertContains(landing_resp, 'data-meta-cta="header_start_trial"')

        # 2. Setting .env META_PIXEL_ENABLED=False suppresses pixel everywhere cleanly
        with override_settings(META_PIXEL_ENABLED=False):
            disabled_resp = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
            self.assertEqual(disabled_resp.status_code, 200)
            self.assertNotContains(disabled_resp, "fbevents.js")
            self.assertNotContains(disabled_resp, "fbq('init'")
            self.assertNotContains(disabled_resp, "111222333444555")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        META_PIXEL_ENABLED=True,
        META_PIXEL_ID="111222333444555",
    )
    def test_db_override_cache_invalidation_and_reset_to_env(self):
        cfg_env = resolve_meta_pixel_config()
        self.assertEqual(cfg_env["source"], "env")
        self.assertTrue(cfg_env["active"])
        self.assertEqual(cfg_env["pixel_id"], "111222333444555")

        # Update DB with custom ID and enabled=True -> invalidates cache immediately
        update_meta_pixel_settings(enabled=True, raw_pixel_id="999888777666555", user=self.superuser)
        cfg_db = resolve_meta_pixel_config()
        self.assertEqual(cfg_db["source"], "platform_admin")
        self.assertTrue(cfg_db["active"])
        self.assertEqual(cfg_db["pixel_id"], "999888777666555")
        # Subsequent read uses warm cache (0 SQL queries)
        with self.assertNumQueries(0):
            self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "999888777666555")

        # Direct ORM save() and delete() (e.g. Django Admin) invalidate cache immediately
        solo = PlatformAnalyticsSettings.get_solo()
        solo.meta_pixel_id = "444333222111000"
        solo.save()
        self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "444333222111000")
        solo.delete()
        self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "111222333444555")

        # Re-apply custom DB ID for downstream checks
        update_meta_pixel_settings(enabled=True, raw_pixel_id="999888777666555", user=self.superuser)

        landing_db = self.client.get("/")
        self.assertContains(landing_db, "fbq('init', '999888777666555')")
        self.assertNotContains(landing_db, "111222333444555")

        # Disable via DB while keeping Tag ID saved
        update_meta_pixel_settings(enabled=False, raw_pixel_id="999888777666555", user=self.superuser)
        cfg_off = resolve_meta_pixel_config()
        self.assertFalse(cfg_off["enabled"])
        self.assertFalse(cfg_off["active"])
        self.assertEqual(cfg_off["pixel_id"], "")
        self.assertEqual(cfg_off["db_pixel_id"], "999888777666555")

        landing_off = self.client.get("/")
        self.assertNotContains(landing_off, "fbevents.js")
        self.assertNotContains(landing_off, "999888777666555")

        # Reset to .env restores fallback immediately
        reset_meta_pixel_settings_to_env(user=self.superuser)
        cfg_reset = resolve_meta_pixel_config()
        self.assertEqual(cfg_reset["source"], "env")
        self.assertTrue(cfg_reset["active"])
        self.assertEqual(cfg_reset["pixel_id"], "111222333444555")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        META_PIXEL_ENABLED=True,
        META_PIXEL_ID="",
    )
    def test_platform_admin_view_rbac_validation_and_live_toggle(self):
        update_url = reverse("inventory:platform_admin_update_meta_pixel")
        dashboard_url = reverse("inventory:platform_admin_dashboard")

        # Non-superuser tenant owner cannot POST or view /platform-admin/
        self.client.force_login(self.owner)
        res_owner = self.client.post(
            update_url,
            {"meta_pixel_id": "555666777888999", "meta_pixel_enabled": "on"},
        )
        self.assertIn(res_owner.status_code, (302, 403))
        self.assertEqual(PlatformAnalyticsSettings.objects.count(), 0)

        # GET on POST-only endpoint returns 405 for authenticated superadmin
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(update_url).status_code, 405)

        # Enabling without any Tag ID (neither DB nor .env) shows info prompt cleanly
        res_empty_on = self.client.post(
            update_url,
            {"meta_pixel_id": "", "meta_pixel_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_empty_on.status_code, 200)
        self.assertContains(res_empty_on, "Add a numeric Tag ID")

        # Invalid Tag ID is rejected and never overwrites state
        res_bad = self.client.post(
            update_url,
            {"meta_pixel_id": "123';alert(1)//", "meta_pixel_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_bad.status_code, 200)
        self.assertContains(res_bad, "5 to 25 numeric digits")
        self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "")

        res_ok = self.client.post(
            update_url,
            {"meta_pixel_id": "555666777888999", "meta_pixel_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertContains(res_ok, "Meta Pixel: Active")
        self.assertContains(res_ok, "(555666777888999)")

        # Invalid POST preserves pre-existing valid Tag ID
        res_bad_after = self.client.post(
            update_url,
            {"meta_pixel_id": "bad-id", "meta_pixel_enabled": "on"},
            follow=True,
        )
        self.assertContains(res_bad_after, "5 to 25 numeric digits")
        self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "555666777888999")

        # CompleteRegistration on /verify-email/pending/ is suppressed when DB toggle is disabled
        update_meta_pixel_settings(enabled=False, raw_pixel_id="555666777888999", user=self.superuser)
        session = self.client.session
        session["pending_verify_email"] = "newlead@example.com"
        session["fire_meta_complete_registration"] = True
        session.save()
        pending_off = self.client.get(reverse("inventory:verify_email_pending"))
        self.assertEqual(pending_off.status_code, 200)
        self.assertNotContains(pending_off, "CompleteRegistration")
        self.assertNotContains(pending_off, "555666777888999")
        update_meta_pixel_settings(enabled=True, raw_pixel_id="555666777888999", user=self.superuser)

        # Anonymous SaaS visitor now receives Meta Pixel script live without restart
        self.client.logout()
        anon_landing = self.client.get("/")
        self.assertContains(anon_landing, "fbq('init', '555666777888999')")

        # Superadmin toggles Meta Pixel off from Platform Control Plane
        self.client.force_login(self.superuser)
        res_disable = self.client.post(
            update_url,
            {"meta_pixel_id": "555666777888999"},
            follow=True,
        )
        self.assertEqual(res_disable.status_code, 200)
        self.assertContains(res_disable, "Meta Pixel: Disabled")

        dash_es = self.client.get(dashboard_url, HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(dash_es, "Meta Pixel: Desactivado")
        self.assertContains(dash_es, "Usar .env")

        self.client.logout()
        anon_disabled = self.client.get("/")
        self.assertNotContains(anon_disabled, "555666777888999")
        self.assertNotContains(anon_disabled, "fbevents.js")

        # Superadmin resets overrides back to .env defaults
        self.client.force_login(self.superuser)
        res_reset = self.client.post(update_url, {"action": "reset"}, follow=True)
        self.assertEqual(res_reset.status_code, 200)
        self.assertContains(res_reset, "Meta Pixel: Not configured")
        self.assertEqual(resolve_meta_pixel_config()["source"], "unconfigured")

        # Django Admin singleton changelist renders cleanly and enforces single row
        admin_url = reverse("admin:inventory_platformanalyticssettings_changelist")
        admin_resp = self.client.get(admin_url)
        self.assertEqual(admin_resp.status_code, 200)
        add_url = reverse("admin:inventory_platformanalyticssettings_add")
        self.assertEqual(self.client.get(add_url).status_code, 403)

    @override_settings(
        ROOT_URLCONF="config.urls",
        IS_SAAS_MODE=False,
        APP_MODE="storefront",
        META_PIXEL_ENABLED=True,
        META_PIXEL_ID="555666777888999",
    )
    def test_storefront_mode_suppresses_meta_pixel_even_when_db_and_env_active(self):
        PlatformAnalyticsSettings.objects.create(
            singleton_key="default",
            meta_pixel_enabled_override=True,
            meta_pixel_id="999888777666555",
        )
        with self.assertNumQueries(0):
            cfg = resolve_meta_pixel_config()
        self.assertFalse(cfg["enabled"])
        self.assertFalse(cfg["active"])
        self.assertEqual(cfg["pixel_id"], "")
        self.assertEqual(cfg["source"], "storefront_disabled")

        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "fbevents.js")
        self.assertNotContains(resp, "999888777666555")
        self.assertNotContains(resp, "555666777888999")

    def test_update_service_rejects_invalid_id(self):
        with self.assertRaises(ValidationError):
            update_meta_pixel_settings(enabled=True, raw_pixel_id="abc-123", user=self.superuser)
