import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inventory.models import (
    DEFAULT_ORG_SLUG,
    Organization,
    OrganizationApprovalStatus,
    OrganizationMembership,
    OrganizationRole,
    Provider,
    ProviderType,
    Subscription,
    get_default_organization_id,
)
from inventory.services.entitlements_service import seed_default_plans

User = get_user_model()


class SaaSAuthAndRoutingTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        cache.clear()

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GTM_CONTAINER_ID="",
    )
    def test_saas_mode_serves_landing_at_root_and_404s_storefront_routes(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Rápido Pack")
        self.assertNotContains(resp, "Alfafar")
        self.assertNotContains(resp, "GTM-PGBXBVXJ")
        self.assertNotContains(resp, "/tienda/")

        for store_path in ("/tienda/", "/como-comprar/", "/go/whatsapp/"):
            self.assertEqual(
                self.client.get(store_path).status_code,
                404,
                f"Expected 404 for {store_path} in APP_MODE=saas",
            )

    @override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront")
    def test_storefront_mode_preserves_public_catalog(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.client.get("/tienda/").status_code, 200)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="1x0000000000000000000000000000000AA",
    )
    def test_registration_enforces_turnstile_when_enabled(self):
        url = reverse("inventory:register")
        bad = self.client.post(
            url,
            {
                "full_name": "Laura Pérez",
                "workspace_name": "Tienda Laura",
                "email": "laura@example.com",
                "password": "Str0ng!Password99",
            },
        )
        self.assertEqual(bad.status_code, 200)
        self.assertFalse(User.objects.filter(email="laura@example.com").exists())
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=False,
        REQUIRE_ADMIN_APPROVAL=False,
    )
    def test_registration_email_verification_provisions_tenant_and_blocks_admin(self):
        resp = self.client.post(
            reverse("inventory:register"),
            {
                "full_name": "Carlos Ruiz",
                "workspace_name": "Bazar Carlos",
                "email": "CARLOS@Example.com",
                "password": "Str0ng!Password99",
            },
        )
        self.assertRedirects(resp, reverse("inventory:verify_email_pending"))

        user = User.objects.get(email="carlos@example.com")
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

        org = Organization.objects.get(owner=user)
        self.assertFalse(org.is_internal_store)
        self.assertEqual(org.approval_status, OrganizationApprovalStatus.APPROVED)
        self.assertTrue(
            OrganizationMembership.objects.filter(
                organization=org, user=user, role=OrganizationRole.OWNER, is_active=True
            ).exists()
        )
        sub = Subscription.objects.get(organization=org)
        self.assertEqual(sub.plan.code, "basic")
        self.assertEqual(sub.status, "pending_checkout")
        self.assertEqual(sub.ai_credits_balance, 0)
        self.assertTrue(
            Provider.objects.filter(organization=org, provider_type=ProviderType.WALK_IN).exists()
        )

        # Verification email sent
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        match = re.search(r"(https?://[^\s]+/verify-email/[^\s]+)", body)
        self.assertIsNotNone(match, f"Verification URL missing from email body: {body}")

        # Resend works and does not leak unknown emails
        resend_unknown = self.client.post(
            reverse("inventory:verify_email_resend"), {"email": "nobody@example.com"}
        )
        self.assertRedirects(resend_unknown, reverse("inventory:verify_email_pending"))
        self.assertEqual(len(mail.outbox), 1)

        resend_ok = self.client.post(
            reverse("inventory:verify_email_resend"), {"email": "carlos@example.com"}
        )
        self.assertRedirects(resend_ok, reverse("inventory:verify_email_pending"))
        self.assertEqual(len(mail.outbox), 2)

        # Click verification link -> activates account
        verify_path = "/" + match.group(1).split("/", 3)[3]
        verify_resp = self.client.get(verify_path)
        self.assertRedirects(verify_resp, reverse("inventory:login"))
        user.refresh_from_db()
        self.assertTrue(user.is_active)

        # Login redirects to /billing/subscribe/ while PENDING_CHECKOUT, blocked from Django Admin
        self.client.force_login(user)
        dash_pending = self.client.get(reverse("inventory:dashboard"))
        self.assertRedirects(dash_pending, reverse("inventory:billing_subscribe"))
        self.assertEqual(self.client.get("/admin/").status_code, 403)

        # Once trial/active subscription completes, dashboard loads 200
        sub.refresh_from_db()
        sub.status = "trialing"
        sub.ai_credits_balance = 20
        sub.save(update_fields=["status", "ai_credits_balance"])
        dash = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(dash.status_code, 200)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=False,
        REQUIRE_ADMIN_APPROVAL=True,
    )
    def test_require_admin_approval_blocks_workspace_until_approved(self):
        self.client.post(
            reverse("inventory:register"),
            {
                "full_name": "Ana Gil",
                "workspace_name": "Beta Ana",
                "email": "ana@example.com",
                "password": "Str0ng!Password99",
            },
        )
        user = User.objects.get(email="ana@example.com")
        org = Organization.objects.get(owner=user)
        self.assertEqual(org.approval_status, OrganizationApprovalStatus.PENDING)

        match = re.search(r"(https?://[^\s]+/verify-email/[^\s]+)", mail.outbox[0].body)
        verify_path = "/" + match.group(1).split("/", 3)[3]
        self.client.get(verify_path)

        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("inventory:dashboard")).status_code, 403)

        org.approval_status = OrganizationApprovalStatus.APPROVED
        org.save(update_fields=["approval_status"])
        sub = org.subscription
        sub.status = "trialing"
        sub.save(update_fields=["status"])
        self.assertEqual(self.client.get(reverse("inventory:dashboard")).status_code, 200)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=False,
    )
    def test_password_reset_flow_end_to_end(self):
        user = User.objects.create_user(
            username="reset@example.com",
            email="reset@example.com",
            password="OldStr0ng!Password",
        )
        org = Organization.objects.create(name="Reset Org", owner=user)
        OrganizationMembership.objects.create(organization=org, user=user, role=OrganizationRole.OWNER)

        reset_resp = self.client.post(
            reverse("inventory:password_reset"), {"email": "reset@example.com"}
        )
        self.assertRedirects(reset_resp, reverse("inventory:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)

        match = re.search(r"(https?://[^\s]+/reset/[^\s]+)", mail.outbox[0].body)
        self.assertIsNotNone(match)
        confirm_path = "/" + match.group(1).split("/", 3)[3]

        get_confirm = self.client.get(confirm_path, follow=True)
        self.assertEqual(get_confirm.status_code, 200)
        final_confirm_url = get_confirm.request["PATH_INFO"]

        post_confirm = self.client.post(
            final_confirm_url,
            {"new_password1": "NewStr0ng!Password88", "new_password2": "NewStr0ng!Password88"},
        )
        self.assertRedirects(post_confirm, reverse("inventory:password_reset_complete"))

        user.refresh_from_db()
        self.assertTrue(user.check_password("NewStr0ng!Password88"))

    @override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront")
    def test_storefront_mode_returns_404_on_saas_registration_and_verification_routes(self):
        self.assertEqual(self.client.get(reverse("inventory:register")).status_code, 404)
        self.assertEqual(self.client.post(reverse("inventory:register"), {}).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("inventory:verify_email_resend"), {"email": "x@example.com"}).status_code,
            404,
        )
        self.assertEqual(self.client.get(reverse("inventory:verify_email_pending")).status_code, 404)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=False,
    )
    @patch("inventory.views_saas.send_mail", side_effect=OSError("Mailjet SMTP unreachable"))
    def test_registration_rolls_back_atomically_when_email_delivery_fails(self, mock_send):
        resp = self.client.post(
            reverse("inventory:register"),
            {
                "full_name": "Elena SMTP",
                "workspace_name": "SMTP Shop",
                "email": "elena_smtp@example.com",
                "password": "Str0ng!Password99",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(mock_send.called)
        self.assertFalse(User.objects.filter(email="elena_smtp@example.com").exists())
        self.assertFalse(Organization.objects.filter(name="SMTP Shop").exists())

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=False,
        REQUIRE_ADMIN_APPROVAL=False,
        META_PIXEL_ID="123456789012345",
    )
    def test_landing_spanish_funnel_and_register_one_shot_meta_pixel(self):
        # 1. Spanish landing funnel renders direct professional sections & PageView pixel (no CompleteRegistration yet)
        landing_es = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(landing_es.status_code, 200)
        self.assertContains(
            landing_es,
            "Controla tu inventario, crea anuncios con IA de verdad y vende en Marketplaces sin bots ni bloqueos.",
        )
        self.assertContains(landing_es, "De tu móvil a Marketplaces en tres pasos")
        self.assertContains(
            landing_es,
            "Prueba de 14 días en Esencial. <strong>Se requiere tarjeta de crédito</strong> para empezar y puedes cancelar cuando quieras.",
        )
        self.assertContains(landing_es, "Un plan claro para vender en serio")
        self.assertContains(landing_es, "Empezar prueba de 14 días")
        self.assertContains(landing_es, 'id="basicPlanCard"')
        self.assertNotContains(landing_es, 'id="landingSectionNav"')
        self.assertNotContains(landing_es, "Plan Pro")
        self.assertNotContains(landing_es, "Plan Negocios")
        self.assertNotContains(landing_es, "heroPhoneMockup")
        self.assertNotContains(landing_es, "volumeGrowthSection")
        self.assertNotContains(landing_es, 'id="preguntas"')
        self.assertNotContains(landing_es, 'id="registro"')
        self.assertNotContains(landing_es, "Sin tarjeta")
        self.assertNotContains(landing_es, "gratis", msg_prefix="Spanish landing must not contain 'gratis'")
        self.assertContains(landing_es, "fbq('init', '123456789012345')")
        self.assertContains(landing_es, "fbq('track', 'PageView')")
        self.assertNotContains(landing_es, "CompleteRegistration")

        # 2. Standalone /register/ signup (without monthly_volume_tier UI) works & preserves errors cleanly
        invalid_resp = self.client.post(
            reverse("inventory:register"),
            {
                "full_name": "Marta Reventa",
                "email": "marta@example.com",
                "password": "123",
            },
            HTTP_ACCEPT_LANGUAGE="es",
        )
        self.assertEqual(invalid_resp.status_code, 200)
        self.assertContains(invalid_resp, "Empieza tu prueba de 14 días en Esencial")
        self.assertNotContains(invalid_resp, 'id="id_workspace_name"')
        self.assertNotContains(invalid_resp, "Correo Profesional")
        self.assertContains(invalid_resp, "Marta Reventa")

        ok_resp = self.client.post(
            reverse("inventory:register"),
            {
                "full_name": "Marta Reventa",
                "email": "marta@example.com",
                "password": "Str0ng!Password99",
            },
            follow=True,
        )
        self.assertRedirects(ok_resp, reverse("inventory:verify_email_pending"))

        org = Organization.objects.get(owner__email="marta@example.com")
        self.assertEqual(org.name, "Marta Reventa")
        self.assertEqual(org.monthly_volume_tier, "")

        # 3. Initial redirect to /verify-email/pending/ fires Meta CompleteRegistration once; reload does not duplicate
        self.assertContains(ok_resp, "fbq('track', 'CompleteRegistration');")

        pending_second = self.client.get(reverse("inventory:verify_email_pending"))
        self.assertEqual(pending_second.status_code, 200)
        self.assertNotContains(pending_second, "CompleteRegistration")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        META_PIXEL_ID="123456';alert(1)//",
    )
    def test_meta_pixel_rejects_non_numeric_values(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "connect.facebook.net")
        self.assertNotContains(resp, "alert(1)")

    @override_settings(
        ROOT_URLCONF="config.urls",
        IS_SAAS_MODE=False,
        APP_MODE="storefront",
        META_PIXEL_ID="123456789012345",
    )
    def test_storefront_mode_never_emits_meta_pixel(self):
        resp = self.client.get("/tienda/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "connect.facebook.net")
        self.assertNotContains(resp, "123456789012345")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=False,
        META_PIXEL_ID="12345",
    )
    def test_inline_signup_error_branches_and_meta_pixel_boundaries(self):
        # Register page renders PageView without CompleteRegistration, hides monthly_volume_tier UI, and accepts 5-digit Pixel ID
        reg_get = self.client.get(reverse("inventory:register"))
        self.assertEqual(reg_get.status_code, 200)
        self.assertContains(reg_get, "fbq('init', '12345')")
        self.assertNotContains(reg_get, "CompleteRegistration")
        self.assertNotContains(reg_get, "id_monthly_volume_tier")

        # Non-ASCII digits & 4-digit Pixel IDs are rejected
        for bad_pixel in ("1234", "١٢٣٤٥"):
            with override_settings(META_PIXEL_ID=bad_pixel):
                bad_resp = self.client.get("/")
                self.assertNotContains(bad_resp, "connect.facebook.net")

        # Seed existing account then post duplicate email to /register/
        User.objects.create_user(username="dup@example.com", email="dup@example.com", password="pw")
        dup_resp = self.client.post(
            reverse("inventory:register"),
            {
                "full_name": "Dup User",
                "email": "dup@example.com",
                "password": "Str0ng!Password99",
            },
        )
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, 'id="err_email"')
        self.assertContains(dup_resp, "Dup User")
        self.assertFalse(self.client.session.get("fire_meta_complete_registration", False))

        # Email delivery failure rolls back & shows alert without CompleteRegistration flag
        with patch("inventory.views_saas.send_mail", side_effect=OSError("Mailjet down")):
            smtp_fail = self.client.post(
                reverse("inventory:register"),
                {
                    "full_name": "Smtp Fail",
                    "email": "smtpfail@example.com",
                    "password": "Str0ng!Password99",
                },
            )
        self.assertEqual(smtp_fail.status_code, 200)
        self.assertContains(smtp_fail, "Unable to send verification email right now.")
        self.assertFalse(User.objects.filter(email="smtpfail@example.com").exists())
        self.assertFalse(self.client.session.get("fire_meta_complete_registration", False))

        # Resend redirects to /verify-email/pending/ and must NOT fire CompleteRegistration
        resend_resp = self.client.post(
            reverse("inventory:verify_email_resend"),
            {"email": "dup@example.com"},
            follow=True,
        )
        self.assertRedirects(resend_resp, reverse("inventory:verify_email_pending"))
        self.assertNotContains(resend_resp, "CompleteRegistration")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        LOGIN_RATE_LIMIT_ATTEMPTS=2,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="1x0000000000000000000000000000000AA",
    )
    def test_register_turnstile_and_registration_rate_limit(self):
        landing = self.client.get("/")
        self.assertNotContains(landing, 'class="cf-turnstile"')
        reg_page = self.client.get(reverse("inventory:register"))
        self.assertContains(reg_page, 'class="cf-turnstile"')

        # Turnstile verification fails -> blocked & counter increments
        with patch("inventory.forms.verify_turnstile_token", return_value=False):
            fail_resp = self.client.post(
                reverse("inventory:register"),
                {
                    "full_name": "Bot One",
                    "email": "bot1@example.com",
                    "password": "Str0ng!Password99",
                    "cf-turnstile-response": "bad-token",
                },
            )
        self.assertEqual(fail_resp.status_code, 200)
        self.assertContains(fail_resp, "Security verification failed.")
        self.assertFalse(User.objects.filter(email="bot1@example.com").exists())

        # Valid token succeeds cleanly & counts attempt toward throttle
        with patch("inventory.forms.verify_turnstile_token", return_value=True):
            ok_resp = self.client.post(
                reverse("inventory:register"),
                {
                    "full_name": "Valid User",
                    "email": "valid_ts@example.com",
                    "password": "Str0ng!Password99",
                    "cf-turnstile-response": "good-token",
                },
            )
        self.assertRedirects(ok_resp, reverse("inventory:verify_email_pending"))

        # 3rd attempt hits LOGIN_RATE_LIMIT_ATTEMPTS=2 limit
        with patch("inventory.forms.verify_turnstile_token", return_value=True):
            throttled = self.client.post(
                reverse("inventory:register"),
                {
                    "full_name": "Third User",
                    "email": "third@example.com",
                    "password": "Str0ng!Password99",
                    "cf-turnstile-response": "good-token",
                },
            )
        self.assertEqual(throttled.status_code, 200)
        self.assertContains(throttled, "Too many registration attempts.")
        self.assertFalse(User.objects.filter(email="third@example.com").exists())

    def test_get_default_organization_id_projects_only_id_and_supports_slug_fallback(self):
        with CaptureQueriesContext(connection) as ctx:
            resolved_id = get_default_organization_id()
        sql = " ".join(q["sql"] for q in ctx.captured_queries)
        self.assertIsInstance(resolved_id, int)
        self.assertNotIn("monthly_volume_tier", sql)

        # Toggle internal flag off and verify slug=DEFAULT_ORG_SLUG fallback uses id-only projection too
        org = Organization.objects.get(pk=resolved_id)
        Organization.objects.filter(pk=org.pk).update(is_internal_store=False, slug=DEFAULT_ORG_SLUG)
        try:
            with CaptureQueriesContext(connection) as ctx_slug:
                fallback_id = get_default_organization_id()
            sql_slug = " ".join(q["sql"] for q in ctx_slug.captured_queries)
            self.assertEqual(fallback_id, org.pk)
            self.assertNotIn("monthly_volume_tier", sql_slug)
        finally:
            Organization.objects.filter(pk=org.pk).update(is_internal_store=True)


class SaaSLandingRevampAndLegalTests(TestCase):
    """Verify Phase 60G Direction B landing structure, growth previews, and real RGPD legal pages."""

    @classmethod
    def setUpTestData(cls):
        seed_default_plans()

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        SAAS_SUPPORT_EMAIL="soporte@rapidopack.es",
    )
    def test_simplified_landing_sections_trial_copy_and_no_removed_sections(self):
        resp_es = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(resp_es.status_code, 200)
        html_es = resp_es.content.decode("utf-8")

        # Retired sections & simulation remain completely absent
        self.assertNotContains(resp_es, 'id="heroPhoneMockup"')
        self.assertNotContains(resp_es, 'id="volumeGrowthSection"')
        self.assertNotContains(resp_es, 'id="preguntas"')
        self.assertNotContains(resp_es, 'id="registro"')
        self.assertNotContains(resp_es, "1 crédito = identificación")
        self.assertNotContains(resp_es, "19 €")
        self.assertNotContains(resp_es, "49 €")
        self.assertNotContains(resp_es, "Plataforma de Staging")

        # Core simplified structure & trial positioning present in ES
        self.assertContains(resp_es, "50 productos activos")
        self.assertContains(resp_es, "Hasta ~50 anuncios con IA / mes")
        self.assertContains(resp_es, "Prueba de 14 días · <strong>Tarjeta de crédito requerida</strong>")
        self.assertContains(resp_es, "Qué incluye")
        self.assertContains(resp_es, 'id="basicPlanCard"')
        self.assertNotContains(resp_es, 'id="landingSectionNav"')
        self.assertNotContains(resp_es, "Plan Pro")
        self.assertNotContains(resp_es, "Plan Negocios")
        self.assertContains(resp_es, 'href="/privacy/"')
        self.assertContains(resp_es, 'href="/terms/"')
        self.assertContains(resp_es, "soporte@rapidopack.es")
        self.assertNotIn("transition-all", html_es)

        resp_en = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(resp_en.status_code, 200)
        self.assertContains(
            resp_en,
            "Control your inventory, create real AI listings, and sell on Marketplaces without bots or account blocks.",
        )
        self.assertContains(
            resp_en,
            "14-day trial on Essential. A <strong>credit card is required</strong> to get started, and you can cancel anytime.",
        )
        self.assertContains(resp_en, "Privacy Policy")
        self.assertContains(resp_en, "Terms of Service")
        self.assertNotContains(resp_en, 'id="landingSectionNav"')
        for section_id in ("como-funciona", "planes"):
            self.assertContains(resp_en, f'id="{section_id}"')
        for removed_id in ("volumeGrowthSection", "preguntas"):
            self.assertNotContains(resp_en, f'id="{removed_id}"')

        # When all public plans are hidden, the #planes section and #basicPlanCard are omitted
        from inventory.models import Plan
        from inventory.services.plan_service import set_plan_public

        basic = Plan.objects.get(code="basic")
        set_plan_public(basic, public=False)
        try:
            resp_no_plans = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
            self.assertEqual(resp_no_plans.status_code, 200)
            self.assertNotContains(resp_no_plans, 'id="planes"')
            self.assertNotContains(resp_no_plans, 'id="basicPlanCard"')
        finally:
            set_plan_public(basic, public=True)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        SAAS_BRAND_NAME="Rápido Pack",
        SAAS_DOMAIN="rapidopack.es",
        SAAS_SUPPORT_EMAIL="legal-team@rapidopack.es",
        SAAS_LEGAL_ENTITY="Rápido Pack Tech SL",
        SAAS_LEGAL_TAX_ID="B12345678",
        SAAS_LEGAL_ADDRESS="C/ Colón 10, Valencia",
    )
    def test_privacy_and_terms_render_env_metadata_and_disclosures_bilingually(self):
        for lang in ("es", "en"):
            privacy = self.client.get(reverse("saas_privacy"), HTTP_ACCEPT_LANGUAGE=lang)
            self.assertEqual(privacy.status_code, 200)
            for token in (
                "Rápido Pack Tech SL",
                "B12345678",
                "C/ Colón 10, Valencia",
                "legal-team@rapidopack.es",
                "Mailjet",
                "Google Gemini",
                "Cloudflare Turnstile",
                "AEPD",
            ):
                self.assertContains(privacy, token)

            terms = self.client.get(reverse("saas_terms"), HTTP_ACCEPT_LANGUAGE=lang)
            self.assertEqual(terms.status_code, 200)
            self.assertContains(terms, "Rápido Pack Tech SL")
            self.assertContains(terms, "legal-team@rapidopack.es")
            self.assertContains(terms, "Wallapop S.L.")

        reg = self.client.get(reverse("inventory:register"), HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(reg.status_code, 200)
        self.assertContains(reg, 'href="/privacy/"')
        self.assertContains(reg, 'href="/terms/"')

    @override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront")
    def test_legal_pages_return_404_in_storefront_mode(self):
        self.assertEqual(self.client.get("/privacy/").status_code, 404)
        self.assertEqual(self.client.get("/terms/").status_code, 404)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
    )
    def test_simplified_plan_feature_rows_included_only_and_multi_plan_modes(self):
        from inventory.models import Plan
        from inventory.services.plan_service import set_plan_active, set_plan_public
        from inventory.views_saas import (
            BASE_CORE_FEATURE_LABELS,
            _build_capacity_rows,
            _build_plan_feature_rows,
        )

        def assert_included_only_rows(rows):
            self.assertGreaterEqual(len(rows), 3)
            self.assertEqual([r["key"] for r in rows[:2]], ["limit_products", "limit_ai_listings"])
            self.assertTrue(all(r["is_limit"] for r in rows[:2]))
            self.assertFalse(any(r["is_limit"] for r in rows[2:]))
            self.assertTrue(all(r["enabled"] for r in rows))

        # Unit boundary checks for _build_capacity_rows and _build_plan_feature_rows
        from django.utils import translation

        with translation.override("en"):
            zero_cap_rows = _build_capacity_rows(active_products=0, ai_listings=0)
            self.assertEqual(str(zero_cap_rows[1]["label"]), "0 AI listings / month")
            no_flags_rows = _build_plan_feature_rows(
                {"team_assistants": False}, capacity_rows=zero_cap_rows, max_seats=5
            )
            self.assertEqual(
                [r["key"] for r in no_flags_rows],
                ["limit_products", "limit_ai_listings"]
                + [f"core_{idx}" for idx in range(len(BASE_CORE_FEATURE_LABELS))],
            )
            single_seat_rows = _build_plan_feature_rows(
                {"team_assistants": True}, capacity_rows=zero_cap_rows, max_seats=1
            )
            self.assertEqual(
                next(r["label"] for r in single_seat_rows if r["key"] == "team_assistants"),
                "Team & Assistant Seats",
            )

        # 1. Launch mode (single horizontal Essential plan, no Pro/Business preview cards): concise included-only bullets
        resp_en = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(resp_en.status_code, 200)
        plans = resp_en.context["plans"]
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0].display_name, "Essential")
        self.assertNotIn("preview_pro_feature_rows", resp_en.context)
        self.assertNotIn("preview_team_feature_rows", resp_en.context)
        assert_included_only_rows(plans[0].feature_rows)
        self.assertEqual(len(plans[0].feature_rows), 5)
        self.assertEqual(plans[0].feature_rows[0]["label"], "50 active products")
        self.assertEqual(plans[0].feature_rows[1]["label"], "Up to ~50 AI listings / month")

        self.assertContains(resp_en, 'id="basicPlanCard"')
        self.assertContains(resp_en, "Included:")
        self.assertNotContains(resp_en, "Not included:")
        self.assertNotContains(resp_en, "✕")
        self.assertNotContains(resp_en, "Pro Plan")
        self.assertNotContains(resp_en, "Business Plan")
        self.assertContains(
            resp_en,
            "Snap your items from your phone, let AI turn photos and brief notes into complete, ready-to-publish listings, and launch whenever you want.",
        )
        self.assertContains(
            resp_en,
            "14-day trial on Essential. A <strong>credit card is required</strong> to get started, and you can cancel anytime.",
        )
        self.assertContains(resp_en, "Zero automated bots, zero risk of account blocks")

        resp_es = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(resp_es.status_code, 200)
        self.assertContains(resp_es, "Esencial")
        self.assertContains(resp_es, "Incluido:")
        self.assertNotContains(resp_es, "No incluido:")
        self.assertNotContains(resp_es, "Plan Pro")
        self.assertNotContains(resp_es, "Plan Negocios")
        self.assertContains(resp_es, "Sin bots automáticos, sin riesgo de bloqueos")

        # 2. Multi-plan mode (public_plan_count >= 2): DB plans render included-only bullets & seat counts
        pro_plan = Plan.objects.get(code="solo-pro")
        team_plan = Plan.objects.get(code="shop-team")
        set_plan_active(pro_plan, active=True)
        set_plan_public(pro_plan, public=True)
        set_plan_active(team_plan, active=True)
        set_plan_public(team_plan, public=True)
        try:
            multi_resp = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
            self.assertEqual(multi_resp.status_code, 200)
            self.assertEqual(multi_resp.context["public_plan_count"], 3)
            for db_plan in multi_resp.context["plans"]:
                assert_included_only_rows(db_plan.feature_rows)
            pro_db_plan = next(p for p in multi_resp.context["plans"] if p.code == "solo-pro")
            pro_keys = [r["key"] for r in pro_db_plan.feature_rows]
            self.assertIn("ai_pricing", pro_keys)
            self.assertIn("ai_policy_analyzer", pro_keys)
            self.assertIn("marketplace_sync", pro_keys)
            self.assertNotIn("ai_web_search", pro_keys)
            self.assertNotIn("inventory_pallets", pro_keys)
            self.assertNotIn("team_assistants", pro_keys)
            self.assertNotIn("initial_policy_check", pro_keys)
            self.assertNotIn("product_audit_log", pro_keys)
            self.assertNotIn("public_storefront", pro_keys)
            multi_html = multi_resp.content.decode("utf-8")
            pro_section = multi_html[multi_html.index(pro_db_plan.display_name) :]
            self.assertRegex(
                pro_section,
                r"Included:</span>\s*<span[^>]*>AI Pricing Estimates</span>",
            )
            self.assertContains(multi_resp, "250 active products")
            self.assertContains(multi_resp, "Up to ~250 AI listings / month")
            self.assertContains(multi_resp, "Team &amp; Assistant Seats (up to 5 seats)")
            self.assertNotContains(multi_resp, "1 credit = photo identification")
            self.assertContains(multi_resp, "Subscribe now")

            multi_es = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
            self.assertContains(multi_es, "Equipo y asistentes (hasta 5 usuarios)")
            self.assertContains(multi_es, "Contratar ahora")
        finally:
            set_plan_public(team_plan, public=False)
            set_plan_active(team_plan, active=False)
            set_plan_public(pro_plan, public=False)
            set_plan_active(pro_plan, active=False)

        reg_en = self.client.get(reverse("inventory:register"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(
            reg_en,
            "Start your 14-day Essential trial, then 9.90 €/mo + 21% VAT. A <strong>credit card is required</strong> to activate it, and you can cancel anytime.",
        )
        self.assertNotContains(reg_en, "free")
        self.assertNotContains(reg_en, "IVA")
        reg_es = self.client.get(reverse("inventory:register"), HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(
            reg_es,
            "Empieza tu prueba de 14 días en Esencial y después serán 9,90 €/mes + 21% IVA. <strong>Se requiere tarjeta de crédito</strong> para activarla y puedes cancelar cuando quieras.",
        )
        self.assertNotContains(reg_es, "gratis")
        self.assertNotContains(reg_es, "VAT")


