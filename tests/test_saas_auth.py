import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from inventory.models import (
    Organization,
    OrganizationApprovalStatus,
    OrganizationMembership,
    OrganizationRole,
    Provider,
    ProviderType,
    Subscription,
)

User = get_user_model()


class SaaSAuthAndRoutingTests(TestCase):
    def setUp(self):
        mail.outbox.clear()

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
        self.assertEqual(sub.plan.code, "free-trial")
        self.assertEqual(sub.ai_credits_balance, 100)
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

        # Login succeeds into dashboard, blocked from Django Admin
        self.client.force_login(user)
        dash = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 403)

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
