from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
    UserProfile,
    get_default_organization,
)
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER
from inventory.services.user_credentials_service import (
    CredentialUpdateError,
    admin_set_user_password,
    admin_update_user_email,
)

User = get_user_model()


class SuperadminUserCredentialsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        cls.assistant_group, _ = Group.objects.get_or_create(name=ROLE_ASSISTANT)

        cls.default_org = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="root_cred@example.com",
            email="root_cred@example.com",
            password="RootStrong!123",
            first_name="Root Admin",
        )
        cls.superadmin.groups.add(cls.manager_group)
        OrganizationMembership.objects.get_or_create(
            organization=cls.default_org,
            user=cls.superadmin,
            defaults={"role": OrganizationRole.OWNER, "is_active": True},
        )

        cls.org_a = Organization.objects.create(name="Shop Alpha", slug="shop-alpha-creds")
        cls.owner_a = User.objects.create_user(
            username="ownera@alpha.es",
            email="ownera@alpha.es",
            password="OwnerPass!123",
            first_name="Owner Alpha",
        )
        cls.owner_a.groups.add(cls.manager_group)
        cls.org_a.owner = cls.owner_a
        cls.org_a.save(update_fields=["owner"])
        OrganizationMembership.objects.create(
            organization=cls.org_a,
            user=cls.owner_a,
            role=OrganizationRole.OWNER,
            is_active=True,
        )

        cls.custom_username_user = User.objects.create_user(
            username="custom_handle_beta",
            email="custom@alpha.es",
            password="CustomPass!123",
            first_name="Custom Handle",
        )
        cls.custom_username_user.groups.add(cls.assistant_group)
        OrganizationMembership.objects.create(
            organization=cls.org_a,
            user=cls.custom_username_user,
            role=OrganizationRole.ASSISTANT,
            is_active=True,
        )

        cls.org_b = Organization.objects.create(name="Shop Beta", slug="shop-beta-creds")
        cls.member_b = User.objects.create_user(
            username="memberb@beta.es",
            email="memberb@beta.es",
            password="BetaPass!123",
            first_name="Beta Member",
        )
        cls.member_b.groups.add(cls.manager_group)
        OrganizationMembership.objects.create(
            organization=cls.org_b,
            user=cls.member_b,
            role=OrganizationRole.OWNER,
            is_active=True,
        )

        cls.staff_non_super = User.objects.create_user(
            username="staff_nonsuper@alpha.es",
            email="staff_nonsuper@alpha.es",
            password="StaffPass!123",
            is_staff=True,
            is_superuser=False,
        )
        cls.staff_non_super.groups.add(cls.manager_group)

    def test_service_update_email_syncs_matching_username_and_clears_pending_email(self):
        profile = UserProfile.objects.create(
            user=self.owner_a,
            pending_email="unverified_pending@alpha.es",
            pending_email_requested_at=timezone.now(),
        )

        updated = admin_update_user_email(
            self.owner_a,
            "  FixedOwner@Alpha.es ",
            acting_user=self.superadmin,
        )
        self.assertEqual(updated, "fixedowner@alpha.es")
        self.owner_a.refresh_from_db()
        profile.refresh_from_db()
        self.assertEqual(self.owner_a.email, "fixedowner@alpha.es")
        self.assertEqual(self.owner_a.username, "fixedowner@alpha.es")
        self.assertEqual(profile.pending_email, "")
        self.assertIsNone(profile.pending_email_requested_at)

        # Custom non-email username must remain unchanged when email is overridden
        admin_update_user_email(
            self.custom_username_user,
            "custom_new@alpha.es",
            acting_user=self.superadmin,
        )
        self.custom_username_user.refresh_from_db()
        self.assertEqual(self.custom_username_user.email, "custom_new@alpha.es")
        self.assertEqual(self.custom_username_user.username, "custom_handle_beta")

    def test_service_update_email_rejects_unauthorized_invalid_overlong_and_duplicates(self):
        with self.assertRaises(CredentialUpdateError):
            admin_update_user_email(self.owner_a, "x@alpha.es", acting_user=self.staff_non_super)

        with self.assertRaises(CredentialUpdateError):
            admin_update_user_email(self.owner_a, "not-an-email", acting_user=self.superadmin)

        with self.assertRaises(CredentialUpdateError):
            admin_update_user_email(self.owner_a, ("a" * 146) + "@a.es", acting_user=self.superadmin)

        with self.assertRaises(CredentialUpdateError):
            admin_update_user_email(self.owner_a, self.member_b.email, acting_user=self.superadmin)

        with self.assertRaises(CredentialUpdateError):
            admin_update_user_email(self.owner_a, self.owner_a.email, acting_user=self.superadmin)

    def test_service_set_password_validates_strength_and_invalidates_target_sessions(self):
        with self.assertRaises(CredentialUpdateError):
            admin_set_user_password(self.owner_a, "short", acting_user=self.superadmin)

        with self.assertRaises(CredentialUpdateError):
            admin_set_user_password(self.owner_a, "password123", acting_user=self.superadmin)

        target_client = Client()
        target_client.force_login(self.owner_a)
        pre_check = target_client.get(reverse("inventory:account_dashboard"))
        self.assertEqual(pre_check.status_code, 200)

        new_pw = admin_set_user_password(
            self.owner_a,
            "FreshStrongPass!987",
            acting_user=self.superadmin,
        )
        self.assertEqual(new_pw, "FreshStrongPass!987")
        self.owner_a.refresh_from_db()
        self.assertTrue(self.owner_a.check_password("FreshStrongPass!987"))

        # Target's old session hash is now invalid and must re-authenticate
        post_check = target_client.get(reverse("inventory:account_dashboard"))
        self.assertEqual(post_check.status_code, 302)
        self.assertIn("/login/", post_check["Location"])

        # Auto-generated random password also works
        temp_pw = admin_set_user_password(
            self.owner_a,
            acting_user=self.superadmin,
            generate_random=True,
        )
        self.assertGreaterEqual(len(temp_pw), 12)
        self.owner_a.refresh_from_db()
        self.assertTrue(self.owner_a.check_password(temp_pw))

    def test_platform_admin_endpoints_enforce_superadmin_org_scope_and_roundtrip(self):
        email_url = reverse(
            "inventory:platform_admin_update_member_email",
            kwargs={"org_id": self.org_a.pk, "user_id": self.owner_a.pk},
        )
        pw_url = reverse(
            "inventory:platform_admin_set_member_password",
            kwargs={"org_id": self.org_a.pk, "user_id": self.owner_a.pk},
        )
        detail_url = reverse("inventory:platform_admin_org_detail", kwargs={"org_id": self.org_a.pk})

        # Non-superusers (even org owner or is_staff=True) are denied 403
        for actor in (self.owner_a, self.staff_non_super):
            self.client.force_login(actor)
            self.assertEqual(self.client.post(email_url, {"new_email": "x@alpha.es"}).status_code, 403)
            self.assertEqual(
                self.client.post(
                    pw_url,
                    {"new_password": "ValidPassword!999", "confirm_password": "ValidPassword!999"},
                ).status_code,
                403,
            )

        # Cross-org IDOR returns 404 and mutates nothing
        self.client.force_login(self.superadmin)
        idor_url = reverse(
            "inventory:platform_admin_update_member_email",
            kwargs={"org_id": self.org_a.pk, "user_id": self.member_b.pk},
        )
        self.assertEqual(self.client.post(idor_url, {"new_email": "hijack@alpha.es"}).status_code, 404)
        self.member_b.refresh_from_db()
        self.assertEqual(self.member_b.email, "memberb@beta.es")

        # Superuser credential modification via org member endpoint is blocked
        OrganizationMembership.objects.create(
            organization=self.org_a,
            user=self.superadmin,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        super_url = reverse(
            "inventory:platform_admin_set_member_password",
            kwargs={"org_id": self.org_a.pk, "user_id": self.superadmin.pk},
        )
        super_block = self.client.post(super_url, {"generate_random": "1"}, follow=True)
        self.assertContains(super_block, "Superuser credentials")

        # Valid email update via Platform Admin UI
        email_ok = self.client.post(email_url, {"new_email": "edited_member@alpha.es"})
        self.assertRedirects(email_ok, detail_url)
        self.owner_a.refresh_from_db()
        self.assertEqual(self.owner_a.email, "edited_member@alpha.es")
        self.assertEqual(self.owner_a.username, "edited_member@alpha.es")

        # Mismatched passwords rejected without changing password
        pw_mismatch = self.client.post(
            pw_url,
            {"new_password": "NewStrongPass!111", "confirm_password": "DifferentPass!222"},
            follow=True,
        )
        self.assertContains(pw_mismatch, "do not match")
        self.owner_a.refresh_from_db()
        self.assertFalse(self.owner_a.check_password("NewStrongPass!111"))

        # Valid manual password update succeeds cleanly without echoing plaintext secret
        pw_ok = self.client.post(
            pw_url,
            {"new_password": "ManualStrongPass!777", "confirm_password": "ManualStrongPass!777"},
            follow=True,
        )
        self.assertEqual(pw_ok.status_code, 200)
        self.assertNotContains(pw_ok, "ManualStrongPass!777")
        self.owner_a.refresh_from_db()
        self.assertTrue(self.owner_a.check_password("ManualStrongPass!777"))

        # Random temporary password shows generated token once
        pw_rand = self.client.post(pw_url, {"generate_random": "1"}, follow=True)
        self.assertContains(pw_rand, "Temporary password:")

    def test_django_admin_email_edit_syncs_matching_username_and_clears_pending_email(self):
        profile = UserProfile.objects.create(
            user=self.owner_a,
            pending_email="stale_admin@alpha.es",
            pending_email_requested_at=timezone.now(),
        )
        self.client.force_login(self.superadmin)
        change_url = reverse("admin:auth_user_change", args=[self.owner_a.pk])
        resp = self.client.post(
            change_url,
            data={
                "username": self.owner_a.username,
                "first_name": self.owner_a.first_name,
                "last_name": "",
                "email": "AdminEdited@Alpha.es",
                "is_active": "on",
                "date_joined_0": self.owner_a.date_joined.strftime("%Y-%m-%d"),
                "date_joined_1": self.owner_a.date_joined.strftime("%H:%M:%S"),
                "profile-TOTAL_FORMS": "1",
                "profile-INITIAL_FORMS": "1",
                "profile-MIN_NUM_FORMS": "0",
                "profile-MAX_NUM_FORMS": "1",
                "profile-0-id": str(profile.pk),
                "profile-0-user": str(self.owner_a.pk),
                "profile-0-phone": "+34 611 222 333",
                "profile-0-pending_email": profile.pending_email,
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.owner_a.refresh_from_db()
        profile.refresh_from_db()
        self.assertEqual(self.owner_a.email, "adminedited@alpha.es")
        self.assertEqual(self.owner_a.username, "adminedited@alpha.es")
        self.assertEqual(profile.phone, "+34 611 222 333")
        self.assertEqual(profile.pending_email, "")
        self.assertIsNone(profile.pending_email_requested_at)
