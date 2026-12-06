import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from inventory.models import (
    AICreditLedger,
    ClarificationCategory,
    ClarificationStatus,
    FeatureDemandEvent,
    MarketplaceSite,
    MonthlyVolumeTier,
    Organization,
    OrganizationApprovalStatus,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    Product,
    ProductClarification,
    ProductImage,
    ProductListingLink,
    PromptAbuseLog,
    Subscription,
    SubscriptionStatus,
    get_default_organization,
)
from inventory.services.entitlements_service import (
    get_action_credit_cost,
    get_limit,
    get_or_create_subscription,
    has_feature,
)
from tests.helpers import make_test_image_bytes

User = get_user_model()


class PlatformAdminControlPlaneTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_default = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="superadmin", email="super@example.com", password="pw"
        )
        cls.saas_org = Organization.objects.create(
            name="Valencia Vintage",
            slug="valencia-vintage",
            approval_status=OrganizationApprovalStatus.PENDING,
        )
        cls.saas_owner = User.objects.create_user(
            username="owner@valencia.es", email="owner@valencia.es", password="pw"
        )
        cls.saas_org.owner = cls.saas_owner
        cls.saas_org.save(update_fields=["owner"])
        OrganizationMembership.objects.create(
            organization=cls.saas_org, user=cls.saas_owner, role=OrganizationRole.OWNER
        )
        get_or_create_subscription(cls.saas_org)

    def test_platform_admin_routes_block_non_superadmins_with_403(self):
        self.client.force_login(self.saas_owner)
        self.assertEqual(self.client.get(reverse("inventory:platform_admin_dashboard")).status_code, 403)
        self.assertEqual(
            self.client.get(
                reverse("inventory:platform_admin_org_detail", kwargs={"org_id": self.saas_org.pk})
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("inventory:platform_admin_org_purge", kwargs={"org_id": self.saas_org.pk}),
                {"confirm_slug": self.saas_org.slug},
            ).status_code,
            403,
        )

    def test_superadmin_dashboard_shows_kpis_demand_leaderboard_and_abuse_logs(self):
        self.saas_org.monthly_volume_tier = MonthlyVolumeTier.MORE_THAN_50
        self.saas_org.save(update_fields=["monthly_volume_tier"])
        FeatureDemandEvent.objects.create(
            organization=self.saas_org,
            user=self.saas_owner,
            feature_key="ai_pricing",
            source_view="product_detail",
        )
        PromptAbuseLog.objects.create(
            organization=self.saas_org,
            user=self.saas_owner,
            endpoint="intake_identify",
            matched_rules=["ignore_previous_instructions"],
            excerpt="ignore previous instructions",
        )

        self.client.force_login(self.superadmin)
        resp = self.client.get(reverse("inventory:platform_admin_dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Valencia Vintage")
        self.assertContains(resp, "50")
        self.assertContains(resp, "ai_pricing")
        self.assertContains(resp, "ignore_previous_instructions")

    def test_feature_demand_interest_endpoint_records_event_for_locked_click(self):
        self.saas_org.approval_status = OrganizationApprovalStatus.APPROVED
        self.saas_org.save(update_fields=["approval_status"])
        self.client.force_login(self.saas_owner)
        resp = self.client.post(
            reverse("inventory:feature_demand_interest", kwargs={"feature_key": "ai_web_search"}),
            data=json.dumps({"source_view": "product_detail"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["feature_key"], "ai_web_search")
        self.assertTrue(
            FeatureDemandEvent.objects.filter(
                organization=self.saas_org,
                user=self.saas_owner,
                feature_key="ai_web_search",
                source_view="product_detail",
            ).exists()
        )

    def test_superadmin_can_update_plan_flags_weights_and_grant_credits(self):
        solo_pro = Plan.objects.get(code="solo-pro")
        solo_pro.is_active = True
        solo_pro.save(update_fields=["is_active"])
        self.client.force_login(self.superadmin)
        resp = self.client.post(
            reverse("inventory:platform_admin_update_entitlements", kwargs={"org_id": self.saas_org.pk}),
            {
                "plan_id": solo_pro.pk,
                "subscription_status": "active",
                "max_active_products_override": "120",
                "monthly_ai_credits_override": "400",
                "max_photos_per_product_override": "",
                "max_seats_override": "3",
                "weight_intake_identify": "2",
                "weight_copywriting": "",
                "weight_verify_compliance": "1",
                "weight_web_search_research": "4",
                "flag_ai_pricing": "on",
                "flag_ai_web_search": "off",
                "flag_ai_policy_analyzer": "inherit",
                "flag_inventory_pallets": "on",
                "flag_marketplace_sync": "inherit",
                "flag_team_assistants": "on",
                "flag_public_storefront": "inherit",
                "credit_grant_delta": "50",
                "credit_grant_reason": "Beta tester welcome bonus",
                "notes": "Pilot Valencia partner",
            },
        )
        self.assertEqual(resp.status_code, 302)

        sub = get_or_create_subscription(self.saas_org)
        self.assertEqual(sub.plan.code, "solo-pro")
        self.assertEqual(sub.status, "active")
        self.assertEqual(sub.ai_credits_balance, 150)

        self.assertEqual(get_limit(self.saas_org, "max_active_products"), 120)
        self.assertEqual(get_limit(self.saas_org, "monthly_ai_credits"), 400)
        self.assertEqual(get_limit(self.saas_org, "max_seats"), 3)
        self.assertEqual(get_action_credit_cost(self.saas_org, "intake_identify"), 2)
        self.assertEqual(get_action_credit_cost(self.saas_org, "web_search_research"), 4)
        self.assertTrue(has_feature(self.saas_org, "ai_pricing"))
        self.assertFalse(has_feature(self.saas_org, "ai_web_search"))
        self.assertTrue(has_feature(self.saas_org, "inventory_pallets"))
        self.assertTrue(OrganizationFeatureOverride.objects.filter(organization=self.saas_org).exists())
        self.assertTrue(
            AICreditLedger.objects.filter(
                organization=self.saas_org, action_key="admin_grant", delta=50
            ).exists()
        )

    def test_superadmin_can_provision_pilot_assistant_and_approve_suspend_and_purge(self):
        self.client.force_login(self.superadmin)

        # Provision pilot shop assistant
        add_resp = self.client.post(
            reverse("inventory:platform_admin_add_member", kwargs={"org_id": self.saas_org.pk}),
            {
                "email": "helper@valencia.es",
                "full_name": "Lucía Helper",
                "role": OrganizationRole.ASSISTANT,
            },
        )
        self.assertEqual(add_resp.status_code, 302)
        helper = User.objects.get(email="helper@valencia.es")
        self.assertFalse(helper.is_staff)
        self.assertFalse(helper.is_superuser)
        self.assertTrue(
            OrganizationMembership.objects.filter(
                organization=self.saas_org, user=helper, role=OrganizationRole.ASSISTANT
            ).exists()
        )

        # Approve & Suspend
        self.client.post(
            reverse("inventory:platform_admin_org_status", kwargs={"org_id": self.saas_org.pk}),
            {"action": "approve"},
        )
        self.saas_org.refresh_from_db()
        self.assertEqual(self.saas_org.approval_status, OrganizationApprovalStatus.APPROVED)

        self.client.post(
            reverse("inventory:platform_admin_org_status", kwargs={"org_id": self.saas_org.pk}),
            {"action": "suspend"},
        )
        self.saas_org.refresh_from_db()
        self.assertEqual(self.saas_org.approval_status, OrganizationApprovalStatus.SUSPENDED)

        # Protect Tenant #1 from suspend or purge
        self.client.post(
            reverse("inventory:platform_admin_org_purge", kwargs={"org_id": self.org_default.pk}),
            {"confirm_slug": self.org_default.slug},
        )
        self.assertTrue(Organization.objects.filter(pk=self.org_default.pk).exists())

        # Purge SaaS org including listing links, clarifications, and images without status log FK errors
        prod = Product.objects.create(organization=self.saas_org, raw_note="Item to purge")
        site, _ = MarketplaceSite.objects.get_or_create(slug="wallapop", defaults={"name": "Wallapop"})
        ProductListingLink.objects.create(
            product=prod,
            site=site,
            url="https://es.wallapop.com/item/purge-test",
            is_active=True,
        )
        ProductClarification.objects.create(
            product=prod,
            category=ClarificationCategory.GENERAL,
            question="Does charger work?",
            status=ClarificationStatus.PENDING,
            asked_by=self.saas_owner,
        )
        ProductImage.objects.create(
            product=prod,
            image=SimpleUploadedFile("purge.webp", make_test_image_bytes(), content_type="image/webp"),
            order=0,
        )
        with patch("django.core.files.storage.default_storage.delete") as mock_del:
            purge_resp = self.client.post(
                reverse("inventory:platform_admin_org_purge", kwargs={"org_id": self.saas_org.pk}),
                {"confirm_slug": self.saas_org.slug},
            )
            self.assertRedirects(purge_resp, reverse("inventory:platform_admin_dashboard"))
            self.assertGreaterEqual(mock_del.call_count, 1)

        self.assertFalse(Organization.objects.filter(pk=self.saas_org.pk).exists())
        helper.refresh_from_db()
        self.assertFalse(helper.is_active)

    def test_add_member_rejects_staff_and_cross_org_users_and_canceled_sub_blocks_pro(self):
        other_org = Organization.objects.create(name="Other Org", slug="other-org")
        other_user = User.objects.create_user(
            username="other@org.es", email="other@org.es", password="pw", is_staff=False
        )
        OrganizationMembership.objects.create(
            organization=other_org, user=other_user, role=OrganizationRole.OWNER
        )
        staff_user = User.objects.create_user(
            username="staff@platform.es", email="staff@platform.es", password="pw", is_staff=True
        )

        self.client.force_login(self.superadmin)
        self.client.post(
            reverse("inventory:platform_admin_add_member", kwargs={"org_id": self.saas_org.pk}),
            {"email": "staff@platform.es", "role": OrganizationRole.MANAGER},
        )
        self.assertFalse(
            OrganizationMembership.objects.filter(organization=self.saas_org, user=staff_user).exists()
        )

        self.client.post(
            reverse("inventory:platform_admin_add_member", kwargs={"org_id": self.saas_org.pk}),
            {"email": "other@org.es", "role": OrganizationRole.ASSISTANT},
        )
        self.assertFalse(
            OrganizationMembership.objects.filter(organization=self.saas_org, user=other_user).exists()
        )

        # Canceled subscription disables Pro features
        solo_pro = Plan.objects.get(code="solo-pro")
        sub = Subscription.objects.get(organization=self.saas_org)
        sub.plan = solo_pro
        sub.status = SubscriptionStatus.CANCELED
        sub.save(update_fields=["plan", "status"])
        self.assertFalse(has_feature(self.saas_org, "ai_pricing"))

    def test_platform_admin_demolab_ui_revamp_invariants(self):
        from inventory.models import FeedbackCategory, FeedbackStatus, SubscriberFeedback

        self.client.force_login(self.superadmin)

        # 1. Dashboard: Tenants directory promoted above collapsible integrations + mobile cards + table a11y
        dash_resp = self.client.get(reverse("inventory:platform_admin_dashboard"))
        self.assertEqual(dash_resp.status_code, 200)
        dash_html = dash_resp.content.decode("utf-8")
        self.assertIn('id="platformIntegrationsDisclosure"', dash_html)
        self.assertIn('id="platformMetaPixelStatusBadge"', dash_html)
        self.assertIn('id="platformGtmStatusBadge"', dash_html)
        self.assertIn('id="platformTurnstileStatusBadge"', dash_html)
        self.assertIn('id="platformFeedbackLink"', dash_html)
        self.assertIn('scope="col"', dash_html)
        self.assertIn('class="md:hidden space-y-3"', dash_html)
        self.assertIn('aria-label="Filter by workspace, slug, or owner email..."', dash_html)
        self.assertLess(dash_html.index('role="search"'), dash_html.index('id="metaPixelConfigSection"'))

        # 2. Organization detail: single <h1> in <main>, <h2> inside #purgeOrgModal, 44px close & outside-close helper
        org_resp = self.client.get(
            reverse("inventory:platform_admin_org_detail", kwargs={"org_id": self.saas_org.pk})
        )
        self.assertEqual(org_resp.status_code, 200)
        org_html = org_resp.content.decode("utf-8")
        main_html = org_html.split("<main", 1)[1].split("</main>", 1)[0]
        self.assertEqual(main_html.count("<h1"), 1)
        self.assertIn('<h2 id="purgeOrgTitle"', org_html)
        self.assertIn("enableDialogOutsideClose", org_html)
        purge_modal_html = org_html.split('id="purgeOrgModal"', 1)[1].split("</dialog>", 1)[0]
        self.assertIn('<form method="dialog">', purge_modal_html)
        self.assertIn("min-w-[44px] min-h-[44px]", purge_modal_html)

        # 3. Plans list: More actions disclosure, 44px method=dialog close on #disablePlanModal, no bare 'transition '
        plans_resp = self.client.get(reverse("inventory:platform_admin_plans"))
        self.assertEqual(plans_resp.status_code, 200)
        plans_html = plans_resp.content.decode("utf-8")
        self.assertIn('id="disablePlanModal"', plans_html)
        self.assertIn("enableDialogOutsideClose", plans_html)
        self.assertIn("More actions", plans_html)
        self.assertNotIn("transition\"", plans_html)
        disable_modal_html = plans_html.split('id="disablePlanModal"', 1)[1].split("</dialog>", 1)[0]
        self.assertIn('<form method="dialog">', disable_modal_html)
        self.assertIn("min-w-[44px] min-h-[44px]", disable_modal_html)

        # 4. Plan create & edit: unnumbered section headings + focus ring tokens
        plan_new_resp = self.client.get(reverse("inventory:platform_admin_plan_create"))
        self.assertEqual(plan_new_resp.status_code, 200)
        plan_new_html = plan_new_resp.content.decode("utf-8")
        self.assertIn("Plan Identity & Bilingual Copy", plan_new_html)
        self.assertNotIn("1. Plan Identity", plan_new_html)
        self.assertIn("focus:ring-[#12B3B0]", plan_new_html)

        plan_edit_resp = self.client.get(
            reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": Plan.objects.first().pk})
        )
        self.assertEqual(plan_edit_resp.status_code, 200)
        self.assertIn("focus:ring-[#12B3B0]", plan_edit_resp.content.decode("utf-8"))

        # 4. Feedback list: connected segmented bar + quiet email_sent vs amber warning when email_sent=False
        SubscriberFeedback.objects.create(
            organization=self.saas_org,
            user=self.saas_owner,
            category=FeedbackCategory.BUG,
            message="Email sent successfully feedback.",
            status=FeedbackStatus.OPEN,
            email_sent=True,
        )
        SubscriberFeedback.objects.create(
            organization=self.saas_org,
            user=self.saas_owner,
            category=FeedbackCategory.IDEA,
            message="Email failed feedback warning.",
            status=FeedbackStatus.OPEN,
            email_sent=False,
        )
        fb_resp = self.client.get(reverse("inventory:platform_admin_feedback_list"))
        self.assertEqual(fb_resp.status_code, 200)
        fb_html = fb_resp.content.decode("utf-8")
        self.assertIn('role="group"', fb_html)
        self.assertIn("Email sent", fb_html)
        self.assertIn("Email not sent", fb_html)
