import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from inventory.models import (
    IntakeBatchSession,
    MarketplaceSite,
    Organization,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    Product,
    PushSubscription,
    Subscription,
    get_default_organization,
)
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER
from inventory.services.entitlements_service import get_or_create_subscription, has_feature
from inventory.services.intake_batch_service import process_pending_intake_batches
from inventory.services.push_service import (
    send_out_of_sync_notification,
    send_push_to_group,
    send_push_to_user,
)

User = get_user_model()


class PlanNotificationsEntitlementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        cls.assistant_group, _ = Group.objects.get_or_create(name=ROLE_ASSISTANT)

        cls.default_org = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="push_super@example.com",
            email="push_super@example.com",
            password="StrongPass!123",
        )
        cls.superadmin.groups.add(cls.manager_group)
        OrganizationMembership.objects.get_or_create(
            organization=cls.default_org,
            user=cls.superadmin,
            defaults={"role": OrganizationRole.OWNER, "is_active": True},
        )

        # Free-trial SaaS organization (push_notifications disabled by default)
        cls.free_plan = Plan.objects.get(code="free-trial")
        cls.solo_plan = Plan.objects.get(code="solo-pro")
        cls.team_plan = Plan.objects.get(code="shop-team")
        cls.unlimited_plan = Plan.objects.get(code="unlimited")

        cls.free_user = User.objects.create_user(
            username="free_owner@example.com",
            email="free_owner@example.com",
            password="StrongPass!123",
            first_name="Free Owner",
        )
        cls.free_user.groups.add(cls.manager_group)
        cls.free_org = Organization.objects.create(
            name="Free Push Shop",
            slug="free-push-shop",
            owner=cls.free_user,
        )
        OrganizationMembership.objects.create(
            organization=cls.free_org,
            user=cls.free_user,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        get_or_create_subscription(cls.free_org)

        # Shop-team organization (push_notifications enabled by default)
        cls.team_user = User.objects.create_user(
            username="team_owner@example.com",
            email="team_owner@example.com",
            password="StrongPass!123",
            first_name="Team Owner",
        )
        cls.team_user.groups.add(cls.manager_group)
        cls.team_org = Organization.objects.create(
            name="Team Push Shop",
            slug="team-push-shop",
            owner=cls.team_user,
        )
        OrganizationMembership.objects.create(
            organization=cls.team_org,
            user=cls.team_user,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        Subscription.objects.update_or_create(
            organization=cls.team_org,
            defaults={"plan": cls.team_plan, "ai_credits_balance": cls.team_plan.monthly_ai_credits},
        )

    def test_seeded_plan_defaults_for_push_notifications(self):
        self.assertFalse(bool(self.free_plan.feature_flags.get("push_notifications")))
        self.assertFalse(bool(self.solo_plan.feature_flags.get("push_notifications")))
        self.assertTrue(bool(self.team_plan.feature_flags.get("push_notifications")))
        self.assertTrue(bool(self.unlimited_plan.feature_flags.get("push_notifications")))

        self.assertFalse(has_feature(self.free_org, "push_notifications"))
        self.assertTrue(has_feature(self.team_org, "push_notifications"))
        self.assertTrue(has_feature(self.default_org, "push_notifications"))

    def test_organization_override_can_grant_or_revoke_push_notifications(self):
        OrganizationFeatureOverride.objects.create(
            organization=self.free_org,
            feature_flags_override={"push_notifications": True},
        )
        self.assertTrue(has_feature(self.free_org, "push_notifications"))

        OrganizationFeatureOverride.objects.create(
            organization=self.team_org,
            feature_flags_override={"push_notifications": False},
        )
        self.assertFalse(has_feature(self.team_org, "push_notifications"))

    @override_settings(
        VAPID_PUBLIC_KEY="test-vapid-public-key",
        VAPID_PRIVATE_KEY="test-vapid-private-key",
        VAPID_CLAIMS_SUB="mailto:push@example.com",
    )
    def test_navbar_hides_push_controls_completely_when_plan_disables_push(self):
        self.client.force_login(self.free_user)
        resp_free = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(resp_free.status_code, 200)
        html_free = resp_free.content.decode("utf-8")
        self.assertNotIn('id="push-toggle-btn"', html_free)
        self.assertNotIn('id="push-test-btn"', html_free)
        self.assertNotIn('id="mobile-push-toggle-btn"', html_free)
        self.assertNotIn("feature=push_notifications", html_free)

        # Shop-team & Tenant #1 get full push UI controls
        self.client.force_login(self.team_user)
        resp_team = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(resp_team.status_code, 200)
        html_team = resp_team.content.decode("utf-8")
        self.assertIn('id="push-toggle-btn"', html_team)
        self.assertIn('id="push-test-btn"', html_team)
        self.assertIn('id="mobile-push-toggle-btn"', html_team)

    @override_settings(
        VAPID_PUBLIC_KEY="test-vapid-public-key",
        VAPID_PRIVATE_KEY="test-vapid-private-key",
        VAPID_CLAIMS_SUB="mailto:push@example.com",
    )
    def test_push_subscribe_and_test_endpoints_return_403_while_unsubscribe_remains_open(self):
        sub = PushSubscription.objects.create(
            user=self.free_user,
            endpoint="https://push.example.com/sub/free-stale",
            p256dh="p256dh-val",
            auth="auth-val",
            is_active=True,
        )
        self.client.force_login(self.free_user)

        sub_resp = self.client.post(
            reverse("inventory:push_subscribe"),
            data=json.dumps({
                "endpoint": "https://push.example.com/sub/new",
                "keys": {"p256dh": "k1", "auth": "a1"},
            }),
            content_type="application/json",
        )
        self.assertEqual(sub_resp.status_code, 403)
        self.assertEqual(sub_resp.json()["feature"], "push_notifications")

        test_resp = self.client.post(
            reverse("inventory:push_test"),
            data=json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(test_resp.status_code, 403)
        self.assertEqual(test_resp.json()["feature"], "push_notifications")

        # Cleanup unsubscribe stays accessible even on downgraded/free plans
        unsub_resp = self.client.post(
            reverse("inventory:push_unsubscribe"),
            data=json.dumps({"endpoint": sub.endpoint}),
            content_type="application/json",
        )
        self.assertEqual(unsub_resp.status_code, 200)
        self.assertFalse(PushSubscription.objects.filter(pk=sub.pk).exists())

    @override_settings(
        VAPID_PUBLIC_KEY="test-vapid-public-key",
        VAPID_PRIVATE_KEY="test-vapid-private-key",
        VAPID_CLAIMS_SUB="mailto:push@example.com",
    )
    def test_backend_push_dispatchers_noop_when_org_lacks_push_notifications(self):
        PushSubscription.objects.create(
            user=self.free_user,
            endpoint="https://push.example.com/sub/free-user",
            p256dh="p256dh-val",
            auth="auth-val",
            is_active=True,
        )
        product = Product.objects.create(
            organization=self.free_org,
            created_by=self.free_user,
            ai_title="Vintage Lamp",
        )
        site = (
            MarketplaceSite.objects.filter(is_active=True).first()
            or MarketplaceSite.objects.create(name="Wallapop Push Test", slug="wallapop-push-test", is_active=True)
        )

        with patch("inventory.services.push_service.send_push_to_subscription") as mock_send:
            sent_user = send_push_to_user(
                self.free_user,
                title="Test",
                body="Body",
                organization=self.free_org,
            )
            sent_group = send_push_to_group(
                ROLE_MANAGER,
                title="Test",
                body="Body",
                organization=self.free_org,
            )
            sent_sync = send_out_of_sync_notification(product, [site])

        self.assertEqual(sent_user, 0)
        self.assertEqual(sent_group, 0)
        self.assertEqual(sent_sync, 0)
        mock_send.assert_not_called()

        # Intake batch processor closes the batch cleanly without calling push dispatcher
        batch = IntakeBatchSession.objects.create(
            organization=self.free_org,
            assistant=self.free_user,
            product_count=2,
        )
        IntakeBatchSession.objects.filter(pk=batch.pk).update(
            last_activity_at=timezone.now() - timedelta(minutes=30)
        )
        with patch("inventory.services.push_service.send_push_to_group") as mock_group_send:
            results = process_pending_intake_batches(debounce_minutes=15)

        mock_group_send.assert_not_called()
        batch.refresh_from_db()
        self.assertTrue(batch.is_notified)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["sent_notifications"], 0)

    def test_platform_admin_plan_management_exposes_and_updates_push_flag(self):
        self.client.force_login(self.superadmin)
        edit_url = reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": self.solo_plan.pk})
        plans_resp = self.client.get(edit_url)
        self.assertEqual(plans_resp.status_code, 200)
        self.assertContains(plans_resp, "flag_push_notifications")

        edit_resp = self.client.post(
            edit_url,
            data={
                "name": self.solo_plan.name,
                "max_active_products": self.solo_plan.max_active_products,
                "max_photos_per_product": self.solo_plan.max_photos_per_product,
                "max_seats": self.solo_plan.max_seats,
                "monthly_ai_credits": self.solo_plan.monthly_ai_credits,
                "flag_push_notifications": "on",
                "flag_ai_vision": "on",
            },
        )
        self.assertEqual(edit_resp.status_code, 302)
        self.solo_plan.refresh_from_db()
        self.assertTrue(bool(self.solo_plan.feature_flags.get("push_notifications")))

    @override_settings(
        IS_SAAS_MODE=True,
        VAPID_PUBLIC_KEY="test-vapid-public-key",
        VAPID_PRIVATE_KEY="test-vapid-private-key",
        VAPID_CLAIMS_SUB="mailto:push@example.com",
    )
    def test_orgless_saas_user_denied_across_navbar_api_and_dispatchers(self):
        orgless = User.objects.create_user(
            username="orgless@example.com",
            email="orgless@example.com",
            password="StrongPass!123",
            first_name="Orphan SaaS",
        )
        PushSubscription.objects.create(
            user=orgless,
            endpoint="https://push.example.com/sub/orgless",
            p256dh="k1",
            auth="a1",
            is_active=True,
        )
        self.client.force_login(orgless)

        acct_resp = self.client.get(reverse("inventory:account_dashboard"))
        self.assertEqual(acct_resp.status_code, 200)
        self.assertNotIn('id="push-toggle-btn"', acct_resp.content.decode("utf-8"))

        sub_resp = self.client.post(
            reverse("inventory:push_subscribe"),
            data=json.dumps({
                "endpoint": "https://push.example.com/sub/orgless-new",
                "keys": {"p256dh": "k1", "auth": "a1"},
            }),
            content_type="application/json",
        )
        self.assertEqual(sub_resp.status_code, 403)

        test_resp = self.client.post(
            reverse("inventory:push_test"),
            data=json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(test_resp.status_code, 403)

        with patch("inventory.services.push_service.send_push_to_subscription") as mock_send:
            sent = send_push_to_user(orgless, title="Ping", body="Body")
        self.assertEqual(sent, 0)
        mock_send.assert_not_called()
