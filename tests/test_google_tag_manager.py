import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.cache.backends.filebased import FileBasedCache
from django.core.exceptions import ValidationError
from django.template.exceptions import TemplateDoesNotExist
from django.template.loader import get_template
from django.test import TestCase, override_settings
from django.urls import NoReverseMatch, reverse

from inventory.models import (
    META_PIXEL_CONFIG_CACHE_KEY,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    PlatformAnalyticsSettings,
)
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER
from inventory.services.marketing_service import (
    reset_gtm_settings_to_env,
    reset_meta_pixel_settings_to_env,
    resolve_gtm_config,
    resolve_meta_pixel_config,
    sanitize_gtm_container_id,
    update_gtm_settings,
    update_meta_pixel_settings,
)

User = get_user_model()


class GoogleTagManagerConfigAndLandingEventsTests(TestCase):
    def setUp(self):
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)
        self.superuser = User.objects.create_superuser(
            username="gtmsuper@example.com",
            email="gtmsuper@example.com",
            password="StrongPass!123",
        )
        self.owner = User.objects.create_user(
            username="gtmowner@example.com",
            email="gtmowner@example.com",
            password="StrongPass!123",
        )
        self.owner_org = Organization.objects.create(
            name="GTM Owner Shop",
            slug="gtm-owner-shop",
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

    def test_sanitize_gtm_container_id_enforces_format_and_normalizes_case(self):
        self.assertEqual(sanitize_gtm_container_id("  gtm-abc1234 "), "GTM-ABC1234")
        self.assertEqual(sanitize_gtm_container_id("GTM-1234"), "GTM-1234")
        self.assertEqual(sanitize_gtm_container_id("GTM-" + ("A1" * 10)), "GTM-" + ("A1" * 10))
        self.assertEqual(sanitize_gtm_container_id("G-ENV1234567"), "")
        self.assertEqual(sanitize_gtm_container_id("UA-123456-1"), "")
        self.assertEqual(sanitize_gtm_container_id("GTM-123"), "")
        self.assertEqual(sanitize_gtm_container_id("GTM-" + ("A" * 21)), "")
        self.assertEqual(sanitize_gtm_container_id("GTM-ABC123';alert(1)//"), "")
        self.assertEqual(sanitize_gtm_container_id("<script>"), "")

    def test_legacy_ga4_template_and_route_removed(self):
        with self.assertRaises(TemplateDoesNotExist):
            get_template("saas/_google_analytics.html")
        with self.assertRaises(NoReverseMatch):
            reverse("inventory:platform_admin_update_ga4")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        SAAS_GTM_ENABLED=True,
        SAAS_GTM_CONTAINER_ID="GTM-ENV1234",
        META_PIXEL_ENABLED=False,
        META_PIXEL_ID="",
    )
    def test_env_fallback_six_public_pages_datalayer_and_disable_toggle(self):
        public_paths = (
            "/",
            reverse("inventory:register"),
            reverse("inventory:login"),
            reverse("saas_privacy"),
            reverse("saas_terms"),
        )
        for path in public_paths:
            resp = self.client.get(path, HTTP_ACCEPT_LANGUAGE="es")
            self.assertEqual(resp.status_code, 200, msg=f"Failed rendering {path}")
            self.assertContains(resp, "https://www.googletagmanager.com/gtm.js?id='+i+dl")
            self.assertContains(resp, "'GTM\\u002DENV1234'")
            self.assertContains(
                resp,
                '<noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-ENV1234"',
            )
            self.assertContains(resp, "window.__SAAS_GTM_ENABLED = true;")
            self.assertNotContains(resp, "googletagmanager.com/gtag/js")
            self.assertNotContains(resp, "window.gtag(")
            self.assertNotContains(resp, "GTM-PGBXBVXJ")

        landing_resp = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(landing_resp, "event: 'view_item'")
        self.assertContains(landing_resp, "item_name: 'saas_landing_value'")
        self.assertContains(landing_resp, "event: 'generate_lead'")
        self.assertContains(landing_resp, "lead_source: leadSource")

        # Pending email verification route renders GTM + one-shot zero-PII sign_up event
        session = self.client.session
        session["pending_verify_email"] = "gtmlead@example.com"
        session["fire_meta_complete_registration"] = True
        session.save()
        pending_resp = self.client.get(reverse("inventory:verify_email_pending"))
        self.assertEqual(pending_resp.status_code, 200)
        self.assertContains(pending_resp, "'GTM\\u002DENV1234'")
        self.assertContains(
            pending_resp,
            '<noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-ENV1234"',
        )
        self.assertContains(pending_resp, "window.dataLayer.push({ event: 'sign_up', method: 'email' });")
        self.assertNotContains(pending_resp, "googletagmanager.com/gtag/js")

        # Subsequent reload consumes one-shot sign_up event while retaining GTM container
        pending_second = self.client.get(reverse("inventory:verify_email_pending"))
        self.assertContains(pending_second, "'GTM\\u002DENV1234'")
        self.assertNotContains(pending_second, "event: 'sign_up'")

        # Authenticated workspace views & Platform Admin must never emit SaaS GTM
        self.client.force_login(self.owner)
        for url_name in ("inventory:dashboard", "inventory:intake", "inventory:account_dashboard"):
            ws_resp = self.client.get(reverse(url_name))
            self.assertEqual(ws_resp.status_code, 200)
            self.assertNotContains(ws_resp, "googletagmanager.com/gtm.js")
            self.assertNotContains(ws_resp, "GTM-ENV1234")
        self.client.force_login(self.superuser)
        pa_resp = self.client.get(reverse("inventory:platform_admin_dashboard"))
        self.assertEqual(pa_resp.status_code, 200)
        self.assertNotContains(pa_resp, "googletagmanager.com/gtm.js")
        self.assertNotContains(pa_resp, "googletagmanager.com/ns.html?id=GTM-ENV1234")
        self.client.logout()

        # .env SAAS_GTM_ENABLED=False suppresses GTM markup across all 6 public pages
        with override_settings(SAAS_GTM_ENABLED=False):
            for path in (*public_paths, reverse("inventory:verify_email_pending")):
                off_resp = self.client.get(path)
                self.assertEqual(off_resp.status_code, 200)
                self.assertNotContains(off_resp, "googletagmanager.com/gtm.js")
                self.assertNotContains(off_resp, "GTM-ENV1234")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        SAAS_GTM_ENABLED=True,
        SAAS_GTM_CONTAINER_ID="GTM-ENV1234",
        META_PIXEL_ENABLED=True,
        META_PIXEL_ID="111222333444555",
    )
    def test_db_override_cache_invalidation_and_independent_reset(self):
        cfg_env = resolve_gtm_config()
        self.assertEqual(cfg_env["source"], "env")
        self.assertTrue(cfg_env["active"])
        self.assertEqual(cfg_env["container_id"], "GTM-ENV1234")

        # Save both Meta Pixel & GTM DB overrides; lowercase input is uppercased cleanly
        update_meta_pixel_settings(enabled=True, raw_pixel_id="999888777666555", user=self.superuser)
        update_gtm_settings(enabled=True, raw_container_id="gtm-dbover99", user=self.superuser)

        cfg_db = resolve_gtm_config()
        self.assertEqual(cfg_db["source"], "platform_admin")
        self.assertTrue(cfg_db["active"])
        self.assertEqual(cfg_db["container_id"], "GTM-DBOVER99")

        # Warm shared cache serves both GTM and Meta Pixel with 0 SQL queries
        with self.assertNumQueries(0):
            self.assertEqual(resolve_gtm_config()["container_id"], "GTM-DBOVER99")
            self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "999888777666555")

        # Direct ORM save() normalizes GTM container ID and invalidates cache
        solo = PlatformAnalyticsSettings.get_solo()
        solo.gtm_container_id = "  gtm-direct77 "
        solo.save()
        self.assertEqual(resolve_gtm_config()["container_id"], "GTM-DIRECT77")

        # Resetting GTM must NOT disturb Meta Pixel overrides
        reset_gtm_settings_to_env(user=self.superuser)
        self.assertEqual(resolve_gtm_config()["source"], "env")
        self.assertEqual(resolve_gtm_config()["container_id"], "GTM-ENV1234")
        self.assertEqual(resolve_meta_pixel_config()["source"], "platform_admin")
        self.assertEqual(resolve_meta_pixel_config()["pixel_id"], "999888777666555")

        # And resetting Meta Pixel must NOT disturb GTM overrides
        update_gtm_settings(enabled=False, raw_container_id="GTM-KEEP1234", user=self.superuser)
        reset_meta_pixel_settings_to_env(user=self.superuser)
        self.assertEqual(resolve_meta_pixel_config()["source"], "env")
        self.assertEqual(resolve_gtm_config()["source"], "platform_admin")
        self.assertFalse(resolve_gtm_config()["enabled"])
        self.assertEqual(resolve_gtm_config()["db_container_id"], "GTM-KEEP1234")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        SAAS_GTM_ENABLED=True,
        SAAS_GTM_CONTAINER_ID="",
    )
    def test_platform_admin_view_rbac_validation_localization_and_reset(self):
        update_url = reverse("inventory:platform_admin_update_gtm")
        dashboard_url = reverse("inventory:platform_admin_dashboard")

        # Non-superuser cannot POST
        self.client.force_login(self.owner)
        res_owner = self.client.post(
            update_url,
            {"gtm_container_id": "GTM-TEST5556", "gtm_enabled": "on"},
        )
        self.assertIn(res_owner.status_code, (302, 403))
        self.assertEqual(PlatformAnalyticsSettings.objects.count(), 0)

        # GET on POST-only endpoint returns 405
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(update_url).status_code, 405)

        # Enable without any Container ID surfaces info guidance
        res_empty_on = self.client.post(
            update_url,
            {"gtm_container_id": "", "gtm_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_empty_on.status_code, 200)
        self.assertContains(res_empty_on, "Add a Container ID")

        # Invalid GTM ID (e.g. GA4 G-... or UA-...) rejected without persisting
        res_bad = self.client.post(
            update_url,
            {"gtm_container_id": "G-12345678", "gtm_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_bad.status_code, 200)
        self.assertContains(res_bad, "must start with &#x27;GTM-&#x27;")
        self.assertEqual(resolve_gtm_config()["container_id"], "")

        # Save valid Container ID (lowercase normalized) + enabled=on
        res_ok = self.client.post(
            update_url,
            {"gtm_container_id": "gtm-live1234", "gtm_enabled": "on"},
            follow=True,
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertContains(res_ok, "GTM: Active")
        self.assertContains(res_ok, "(GTM-LIVE1234)")

        # Subsequent invalid POST preserves existing valid Container ID
        res_bad_after = self.client.post(
            update_url,
            {"gtm_container_id": "UA-INVALID-1", "gtm_enabled": "on"},
            follow=True,
        )
        self.assertContains(res_bad_after, "must start with &#x27;GTM-&#x27;")
        self.assertEqual(resolve_gtm_config()["container_id"], "GTM-LIVE1234")

        # Anonymous public visitor receives GTM container live across pages
        self.client.logout()
        anon_landing = self.client.get("/")
        self.assertContains(anon_landing, "'GTM\\u002DLIVE1234'")
        self.assertContains(
            anon_landing,
            '<noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-LIVE1234"',
        )

        # Superadmin toggles GTM off and inspects Spanish localization
        self.client.force_login(self.superuser)
        res_disable = self.client.post(
            update_url,
            {"gtm_container_id": "GTM-LIVE1234"},
            follow=True,
        )
        self.assertEqual(res_disable.status_code, 200)
        self.assertContains(res_disable, "GTM: Disabled")

        dash_es = self.client.get(dashboard_url, HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(dash_es, "GTM: Desactivado")
        self.assertContains(dash_es, "Google Tag Manager (GTM) en SaaS")
        self.assertContains(dash_es, "Guardar GTM")

        self.client.logout()
        anon_off = self.client.get("/")
        self.assertNotContains(anon_off, "googletagmanager.com/gtm.js")
        self.assertNotContains(anon_off, "GTM-LIVE1234")

        # Reset to .env clears DB overrides
        self.client.force_login(self.superuser)
        res_reset = self.client.post(update_url, {"action": "reset"}, follow=True)
        self.assertContains(res_reset, "GTM: Not configured")
        self.assertEqual(resolve_gtm_config()["source"], "unconfigured")

        # Enabling GTM with blank DB ID when .env already supplies SAAS_GTM_CONTAINER_ID reports enabled cleanly
        with override_settings(SAAS_GTM_CONTAINER_ID="GTM-ENV1234"):
            res_env_inherited = self.client.post(
                update_url,
                {"gtm_container_id": "", "gtm_enabled": "on"},
                follow=True,
            )
            self.assertContains(res_env_inherited, "Google Tag Manager settings saved and enabled.")
            # Legacy GA4 cache entry lacking db_gtm_container_id refreshes cleanly on read
            cache.set(META_PIXEL_CONFIG_CACHE_KEY, {"db_pixel_id": "", "db_ga4_measurement_id": "G-OLD123456"})
            self.assertEqual(resolve_gtm_config()["container_id"], "GTM-ENV1234")

        # Django Admin exposes GTM fields
        admin_resp = self.client.get(reverse("admin:inventory_platformanalyticssettings_changelist"))
        self.assertEqual(admin_resp.status_code, 200)
        self.assertContains(admin_resp, "gtm_container_id")

    @override_settings(
        ROOT_URLCONF="config.urls",
        IS_SAAS_MODE=False,
        APP_MODE="storefront",
        GTM_CONTAINER_ID="GTM-PGBXBVXJ",
        SAAS_GTM_ENABLED=True,
        SAAS_GTM_CONTAINER_ID="GTM-STOREBLOCK1",
    )
    def test_storefront_mode_suppresses_saas_gtm_with_zero_queries_and_keeps_storefront_container(self):
        PlatformAnalyticsSettings.objects.create(
            singleton_key="default",
            gtm_enabled_override=True,
            gtm_container_id="GTM-STOREBLOCK2",
        )
        with self.assertNumQueries(0):
            cfg = resolve_gtm_config()
        self.assertFalse(cfg["enabled"])
        self.assertFalse(cfg["active"])
        self.assertEqual(cfg["container_id"], "")
        self.assertEqual(cfg["source"], "storefront_disabled")

        # Storefront home keeps storefront GTM-PGBXBVXJ and never loads SaaS GTM IDs or GA4 gtag.js
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "GTM-PGBXBVXJ")
        self.assertNotContains(resp, "GTM-STOREBLOCK1")
        self.assertNotContains(resp, "GTM-STOREBLOCK2")
        self.assertNotContains(resp, "googletagmanager.com/gtag/js")

        # Storefront staff login (/panel/ or /login/) also suppresses SaaS GTM cleanly
        login_resp = self.client.get(reverse("inventory:login"))
        self.assertEqual(login_resp.status_code, 200)
        self.assertNotContains(login_resp, "GTM-STOREBLOCK1")
        self.assertNotContains(login_resp, "GTM-STOREBLOCK2")
        self.assertNotContains(login_resp, "googletagmanager.com/gtm.js")

    def test_model_validator_rejects_invalid_gtm_id_and_service_validates(self):
        with self.assertRaises(ValidationError):
            update_gtm_settings(enabled=True, raw_container_id="G-INVALID123", user=self.superuser)

        obj = PlatformAnalyticsSettings.get_solo()
        obj.gtm_container_id = "  gtm-abc1234 "
        obj.full_clean()
        self.assertEqual(obj.gtm_container_id, "GTM-ABC1234")

        obj.gtm_container_id = "bad-id"
        with self.assertRaises(ValidationError):
            obj.full_clean()

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        SAAS_GTM_ENABLED=False,
        SAAS_GTM_CONTAINER_ID="GTM-ENVDIS1",
    )
    def test_db_override_enables_gtm_when_env_disabled_and_sanitizes_unsanitized_reads(self):
        # 1. DB override enabled=True overrides .env SAAS_GTM_ENABLED=False
        update_gtm_settings(enabled=True, raw_container_id="gtm-dbwins1", user=self.superuser)
        cfg = resolve_gtm_config()
        self.assertTrue(cfg["enabled"])
        self.assertTrue(cfg["active"])
        self.assertEqual(cfg["container_id"], "GTM-DBWINS1")
        self.assertEqual(cfg["source"], "platform_admin")

        # 2. Direct DB/env injection bypassing clean()/forms is still stripped on read
        PlatformAnalyticsSettings.objects.filter(singleton_key="default").update(
            gtm_container_id="GTM-BAD';alert(1)//"
        )
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)
        with override_settings(SAAS_GTM_CONTAINER_ID="GTM-BAD<script>"):
            sanitized_cfg = resolve_gtm_config()
            self.assertEqual(sanitized_cfg["container_id"], "")
            self.assertFalse(sanitized_cfg["active"])

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        SAAS_GTM_ENABLED=True,
        SAAS_GTM_CONTAINER_ID="",
    )
    def test_anonymous_manager_and_assistant_blocked_and_file_cache_shared_across_workers(self):
        update_url = reverse("inventory:platform_admin_update_gtm")

        # Anonymous POST redirects to login without creating settings row
        self.assertEqual(self.client.post(update_url, {"gtm_container_id": "GTM-ANON1234"}).status_code, 302)

        mgr_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        asst_group, _ = Group.objects.get_or_create(name=ROLE_ASSISTANT)
        manager = User.objects.create_user(username="gtmmgr", email="gtmmgr@example.com", password="pw")
        manager.groups.add(mgr_group)
        assistant = User.objects.create_user(username="gtmasst", email="gtmasst@example.com", password="pw")
        assistant.groups.add(asst_group)

        for non_super in (manager, assistant):
            self.client.force_login(non_super)
            res = self.client.post(update_url, {"gtm_container_id": "GTM-BLOCK123", "gtm_enabled": "on"})
            self.assertEqual(res.status_code, 403)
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
            update_gtm_settings(enabled=True, raw_container_id="GTM-WORK1234", user=self.superuser)
            self.assertEqual(resolve_gtm_config()["container_id"], "GTM-WORK1234")
            self.assertIsNotNone(worker_two_cache.get(META_PIXEL_CONFIG_CACHE_KEY))

            update_gtm_settings(enabled=False, raw_container_id="GTM-WORK1234", user=self.superuser)
            self.assertIsNone(worker_two_cache.get(META_PIXEL_CONFIG_CACHE_KEY))
            self.assertFalse(resolve_gtm_config()["active"])
