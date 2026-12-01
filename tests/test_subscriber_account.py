import re

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from inventory.admin import CustomUserAdmin, manager_admin_site
from inventory.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
    UserProfile,
    get_default_organization,
    get_or_create_user_profile,
)
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER
from inventory.services.entitlements_service import get_or_create_subscription

User = get_user_model()


class SubscriberAccountDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        cls.assistant_group, _ = Group.objects.get_or_create(name=ROLE_ASSISTANT)

        cls.default_org = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="acct_super@example.com",
            email="acct_super@example.com",
            password="SuperStrong!123",
            first_name="Admin Root",
        )
        cls.superadmin.groups.add(cls.manager_group)
        OrganizationMembership.objects.get_or_create(
            organization=cls.default_org,
            user=cls.superadmin,
            defaults={"role": OrganizationRole.OWNER, "is_active": True},
        )

        cls.owner = User.objects.create_user(
            username="owner@shop.es",
            email="owner@shop.es",
            password="OldPassword!123",
            first_name="Clara Ruiz",
        )
        cls.owner.groups.add(cls.manager_group)
        cls.org = Organization.objects.create(
            name="Vintage Valencia",
            slug="vintage-valencia-acct",
            owner=cls.owner,
        )
        OrganizationMembership.objects.create(
            organization=cls.org,
            user=cls.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        get_or_create_subscription(cls.org)

        cls.assistant = User.objects.create_user(
            username="assistant@shop.es",
            email="assistant@shop.es",
            password="AssistPass!123",
            first_name="Mateo Sol",
        )
        cls.assistant.groups.add(cls.assistant_group)
        OrganizationMembership.objects.create(
            organization=cls.org,
            user=cls.assistant,
            role=OrganizationRole.ASSISTANT,
            is_active=True,
        )

    def setUp(self):
        cache.clear()
        mail.outbox.clear()

    def test_account_dashboard_requires_login(self):
        resp = self.client.get(reverse("inventory:account_dashboard"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp["Location"])

    def test_account_dashboard_renders_plan_quota_and_creates_profile_in_both_locales(self):
        self.client.force_login(self.owner)
        self.assertFalse(UserProfile.objects.filter(user=self.owner).exists())

        with override_settings(IS_SAAS_MODE=True):
            resp_en = self.client.get(reverse("inventory:account_dashboard"), HTTP_ACCEPT_LANGUAGE="en")
            self.assertEqual(resp_en.status_code, 200)
            self.assertContains(resp_en, "Vintage Valencia")
            self.assertContains(resp_en, "Free Trial")
            self.assertContains(resp_en, 'id="accountProfileForm"')
            self.assertContains(resp_en, 'id="accountEmailForm"')
            self.assertContains(resp_en, 'id="accountPasswordForm"')
            self.assertContains(resp_en, 'id="accountAiCapacityCard"')
            self.assertContains(resp_en, "Monthly AI Capacity")
            self.assertContains(resp_en, "100%")
            self.assertContains(resp_en, "~50")
            self.assertContains(resp_en, "Deep AI Web Search")
            # Storefront feature stays hidden in SaaS mode
            self.assertNotContains(resp_en, "Public Storefront")

            resp_es = self.client.get(reverse("inventory:account_dashboard"), HTTP_ACCEPT_LANGUAGE="es")
            self.assertEqual(resp_es.status_code, 200)
            self.assertContains(resp_es, "Cuenta y suscripción")
            self.assertContains(resp_es, "Capacidad de IA mensual")
            self.assertContains(resp_es, "anuncios con IA")
            self.assertContains(resp_es, "Guardar perfil")

            # Exhausted state + reset date rendering
            from datetime import timedelta

            from django.utils import timezone

            sub = get_or_create_subscription(self.org)
            sub.ai_credits_balance = 0
            sub.current_period_end = timezone.now() + timedelta(days=14)
            sub.save(update_fields=["ai_credits_balance", "current_period_end"])
            try:
                exhausted_en = self.client.get(reverse("inventory:account_dashboard"), HTTP_ACCEPT_LANGUAGE="en")
                self.assertContains(exhausted_en, "0%")
                self.assertContains(exhausted_en, "0 / ~50")
                self.assertContains(exhausted_en, "Resets")
            finally:
                sub.ai_credits_balance = 100
                sub.current_period_end = None
                sub.save(update_fields=["ai_credits_balance", "current_period_end"])

        self.assertTrue(UserProfile.objects.filter(user=self.owner).exists())

    def test_profile_and_phone_update_and_owner_only_workspace_rename(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("inventory:account_update_profile"),
            data={
                "full_name": "Clara   Ruiz Gómez",
                "phone": "  +34   612 345 678  ",
                "workspace_name": "Vintage Valencia Sur",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.owner.refresh_from_db()
        self.org.refresh_from_db()
        profile = UserProfile.objects.get(user=self.owner)
        self.assertEqual(self.owner.first_name, "Clara Ruiz Gómez")
        self.assertEqual(profile.phone, "+34 612 345 678")
        self.assertEqual(self.org.name, "Vintage Valencia Sur")

        # Invalid phone rejected cleanly
        bad_resp = self.client.post(
            reverse("inventory:account_update_profile"),
            data={
                "full_name": "Clara Ruiz",
                "phone": "123",
                "workspace_name": "Vintage Valencia Sur",
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, 'id="err_account_phone"')

        # Non-owner (Assistant) can update own phone & name but cannot rename workspace
        self.client.force_login(self.assistant)
        asst_resp = self.client.post(
            reverse("inventory:account_update_profile"),
            data={
                "full_name": "Mateo Soler",
                "phone": "+34 699 111 222",
                "workspace_name": "Hijacked Workspace",
            },
            follow=True,
        )
        self.assertEqual(asst_resp.status_code, 200)
        self.assistant.refresh_from_db()
        self.org.refresh_from_db()
        self.assertEqual(self.assistant.first_name, "Mateo Soler")
        self.assertEqual(UserProfile.objects.get(user=self.assistant).phone, "+34 699 111 222")
        self.assertEqual(self.org.name, "Vintage Valencia Sur")

    def test_password_change_preserves_session_and_rejects_invalid_inputs(self):
        self.client.force_login(self.owner)

        wrong_pw = self.client.post(
            reverse("inventory:account_change_password"),
            data={
                "current_password": "WrongPassword!",
                "new_password1": "BrandNewPass!456",
                "new_password2": "BrandNewPass!456",
            },
        )
        self.assertEqual(wrong_pw.status_code, 200)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("OldPassword!123"))

        mismatch_pw = self.client.post(
            reverse("inventory:account_change_password"),
            data={
                "current_password": "OldPassword!123",
                "new_password1": "BrandNewPass!456",
                "new_password2": "DifferentPass!789",
            },
        )
        self.assertEqual(mismatch_pw.status_code, 200)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("OldPassword!123"))

        ok_resp = self.client.post(
            reverse("inventory:account_change_password"),
            data={
                "current_password": "OldPassword!123",
                "new_password1": "BrandNewPass!456",
                "new_password2": "BrandNewPass!456",
            },
        )
        self.assertRedirects(ok_resp, reverse("inventory:account_dashboard"))
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("BrandNewPass!456"))

        # Session must remain authenticated after password change
        still_logged_in = self.client.get(reverse("inventory:account_dashboard"))
        self.assertEqual(still_logged_in.status_code, 200)

    def test_verified_email_change_flow_resend_cancel_and_replay_protection(self):
        self.client.force_login(self.owner)

        # Reject duplicate email belonging to assistant
        dup_resp = self.client.post(
            reverse("inventory:account_request_email_change"),
            data={
                "new_email": "assistant@shop.es",
                "current_password": "OldPassword!123",
            },
        )
        self.assertEqual(dup_resp.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        # Valid request leaves existing email untouched and mails verification link to NEW inbox
        req_resp = self.client.post(
            reverse("inventory:account_request_email_change"),
            data={
                "new_email": "NewOwner@Shop.es",
                "current_password": "OldPassword!123",
            },
        )
        self.assertRedirects(req_resp, reverse("inventory:account_dashboard"))
        self.owner.refresh_from_db()
        profile = get_or_create_user_profile(self.owner)
        self.assertEqual(self.owner.email, "owner@shop.es")
        self.assertEqual(profile.pending_email, "newowner@shop.es")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["newowner@shop.es"])

        match_first = re.search(r"(/account/email/confirm/[^\s]+)", mail.outbox[0].body)
        self.assertIsNotNone(match_first)
        first_confirm_url = match_first.group(1)

        # Test resend
        resend_resp = self.client.post(reverse("inventory:account_resend_email_change"))
        self.assertRedirects(resend_resp, reverse("inventory:account_dashboard"))
        self.assertEqual(len(mail.outbox), 2)

        # Test cancel invalidates pending change and rejects confirmation link
        cancel_resp = self.client.post(reverse("inventory:account_cancel_email_change"))
        self.assertRedirects(cancel_resp, reverse("inventory:account_dashboard"))
        profile.refresh_from_db()
        self.assertEqual(profile.pending_email, "")
        cancelled_confirm = self.client.get(first_confirm_url, follow=True)
        self.assertEqual(cancelled_confirm.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.email, "owner@shop.es")

        # Request again and confirm cleanly
        mail.outbox.clear()
        self.client.post(
            reverse("inventory:account_request_email_change"),
            data={
                "new_email": "clara.new@shop.es",
                "current_password": "OldPassword!123",
            },
        )
        self.assertEqual(len(mail.outbox), 1)
        confirm_url = re.search(r"(/account/email/confirm/[^\s]+)", mail.outbox[0].body).group(1)

        ok_confirm = self.client.get(confirm_url, follow=True)
        self.assertEqual(ok_confirm.status_code, 200)
        self.owner.refresh_from_db()
        profile.refresh_from_db()
        self.assertEqual(self.owner.email, "clara.new@shop.es")
        # username stayed synchronized because it matched old_email
        self.assertEqual(self.owner.username, "clara.new@shop.es")
        self.assertEqual(profile.pending_email, "")

        # Replay of consumed confirmation token fails safely
        replay_resp = self.client.get(confirm_url, follow=True)
        self.assertContains(replay_resp, "no longer valid")

        # Tampered token fails safely
        bad_token = self.client.get(
            reverse("inventory:account_confirm_email_change", kwargs={"token": "tampered-token"}),
            follow=True,
        )
        self.assertContains(bad_token, "invalid or has expired")

    @override_settings(IS_SAAS_MODE=True, TURNSTILE_ENABLED=False, REQUIRE_ADMIN_APPROVAL=False)
    def test_saas_register_persists_optional_phone_and_allows_blank(self):
        # Optional phone provided
        resp_with_phone = self.client.post(
            reverse("inventory:register"),
            data={
                "full_name": "Marta López",
                "phone": "+34 644 555 666",
                "workspace_name": "Tienda Marta",
                "email": "marta@tiendamarta.es",
                "password": "MartaPassword!123",
            },
        )
        self.assertEqual(resp_with_phone.status_code, 302)
        marta = User.objects.get(email="marta@tiendamarta.es")
        self.assertEqual(UserProfile.objects.get(user=marta).phone, "+34 644 555 666")

        # Optional phone omitted
        resp_no_phone = self.client.post(
            reverse("inventory:register"),
            data={
                "full_name": "Pedro Díaz",
                "phone": "",
                "workspace_name": "Tienda Pedro",
                "email": "pedro@tiendapedro.es",
                "password": "PedroPassword!123",
            },
        )
        self.assertEqual(resp_no_phone.status_code, 302)
        pedro = User.objects.get(email="pedro@tiendapedro.es")
        self.assertEqual(UserProfile.objects.get(user=pedro).phone, "")

    @override_settings(IS_SAAS_MODE=True)
    def test_platform_admin_member_provisioning_validates_and_displays_phone(self):
        self.client.force_login(self.superadmin)
        add_url = reverse("inventory:platform_admin_add_member", kwargs={"org_id": self.org.pk})
        detail_url = reverse("inventory:platform_admin_org_detail", kwargs={"org_id": self.org.pk})

        bad_phone = self.client.post(
            add_url,
            data={
                "email": "badphone@shop.es",
                "full_name": "Bad Phone",
                "phone": "not-a-phone",
                "role": OrganizationRole.ASSISTANT,
            },
        )
        self.assertRedirects(bad_phone, detail_url)
        self.assertFalse(User.objects.filter(email="badphone@shop.es").exists())

        ok_add = self.client.post(
            add_url,
            data={
                "email": "staffphone@shop.es",
                "full_name": "Sofía Staff",
                "phone": "+34 688 999 000",
                "role": OrganizationRole.MANAGER,
                "password": "StaffPassword!123",
            },
        )
        self.assertRedirects(ok_add, detail_url)
        staff_user = User.objects.get(email="staffphone@shop.es")
        self.assertEqual(UserProfile.objects.get(user=staff_user).phone, "+34 688 999 000")

        detail_resp = self.client.get(detail_url)
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, "+34 688 999 000")

    def test_django_admin_displays_user_profile_phone(self):
        get_or_create_user_profile(self.owner)
        profile = UserProfile.objects.get(user=self.owner)
        profile.phone = "+34 600 123 456"
        profile.save(update_fields=["phone"])
        self.owner.refresh_from_db()

        user_admin = CustomUserAdmin(User, manager_admin_site)
        self.assertEqual(user_admin.phone_display(self.owner), "+34 600 123 456")

        self.client.force_login(self.superadmin)
        changelist = self.client.get(reverse("admin:auth_user_changelist"))
        self.assertEqual(changelist.status_code, 200)
        self.assertContains(changelist, "+34 600 123 456")

    def test_manager_cannot_rename_workspace(self):
        manager = User.objects.create_user(
            username="manager_nonowner@shop.es",
            email="manager_nonowner@shop.es",
            password="MgrPassword!123",
            first_name="Laura Gestora",
        )
        manager.groups.add(self.manager_group)
        OrganizationMembership.objects.create(
            organization=self.org,
            user=manager,
            role=OrganizationRole.MANAGER,
            is_active=True,
        )
        original_org_name = self.org.name
        self.client.force_login(manager)
        resp = self.client.post(
            reverse("inventory:account_update_profile"),
            data={
                "full_name": "Laura Gestora Actualizada",
                "phone": "+34 655 444 333",
                "workspace_name": "Unauthorized Manager Rename",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.org.refresh_from_db()
        manager.refresh_from_db()
        self.assertEqual(manager.first_name, "Laura Gestora Actualizada")
        self.assertEqual(UserProfile.objects.get(user=manager).phone, "+34 655 444 333")
        self.assertEqual(self.org.name, original_org_name)

    def test_email_change_overwrite_rate_limit_and_max_length_guard(self):
        self.client.force_login(self.owner)

        # Reject 151+ character emails before PostgreSQL username VARCHAR(150) overflow
        overlong_email = ("a" * 145) + "@shop.es"
        long_resp = self.client.post(
            reverse("inventory:account_request_email_change"),
            data={"new_email": overlong_email, "current_password": "OldPassword!123"},
        )
        self.assertEqual(long_resp.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        # Overwriting pending_email invalidates earlier token B cleanly
        self.client.post(
            reverse("inventory:account_request_email_change"),
            data={"new_email": "tokenb@shop.es", "current_password": "OldPassword!123"},
        )
        token_b_url = re.search(r"(/account/email/confirm/[^\s]+)", mail.outbox[0].body).group(1)

        self.client.post(
            reverse("inventory:account_request_email_change"),
            data={"new_email": "tokenc@shop.es", "current_password": "OldPassword!123"},
        )
        self.assertEqual(len(mail.outbox), 2)

        stale_b_resp = self.client.get(token_b_url, follow=True)
        self.assertContains(stale_b_resp, "no longer valid")
        self.owner.refresh_from_db()
        self.assertNotEqual(self.owner.email, "tokenb@shop.es")

        # Burn remaining quota (2 requests + 3 resends = 5 total); 6th attempt must be throttled
        for _idx in range(3):
            self.client.post(reverse("inventory:account_resend_email_change"))
        self.assertEqual(len(mail.outbox), 5)

        throttled = self.client.post(
            reverse("inventory:account_request_email_change"),
            data={"new_email": "throttled@shop.es", "current_password": "OldPassword!123"},
        )
        self.assertEqual(throttled.status_code, 200)
        self.assertEqual(len(mail.outbox), 5)
        self.assertContains(throttled, "Too many email change requests")
