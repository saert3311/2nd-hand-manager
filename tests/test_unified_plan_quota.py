from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from inventory.models import (
    Organization,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    Product,
    ProductStatus,
)
from inventory.permissions import ROLE_MANAGER
from inventory.services.entitlements_service import (
    compute_plan_quota_metrics,
    get_entitlement_snapshot,
    get_or_create_subscription,
    seed_default_plans,
)

User = get_user_model()


class UnifiedPlanQuotaTests(TestCase):
    def setUp(self):
        seed_default_plans()
        self.free_trial = Plan.objects.get(code="free-trial")
        self.unlimited_plan = Plan.objects.get(code="unlimited")
        self.managers_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)

        self.owner = User.objects.create_user(
            username="quota_owner@example.com",
            email="quota_owner@example.com",
            password="StrongPass!123",
        )
        self.owner.groups.add(self.managers_group)
        self.org = Organization.objects.create(
            name="Quota Test Shop",
            slug="quota-test-shop",
            owner=self.owner,
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        self.sub = get_or_create_subscription(self.org)
        self.sub.plan = self.free_trial
        self.sub.ai_credits_balance = 100
        self.sub.save(update_fields=["plan", "ai_credits_balance"])

        self.unlimited_user = User.objects.create_user(
            username="quota_unlimited@example.com",
            email="quota_unlimited@example.com",
            password="StrongPass!123",
        )
        self.unlimited_user.groups.add(self.managers_group)
        self.unlimited_org = Organization.objects.create(
            name="Quota Unlimited Shop",
            slug="quota-unlimited-shop",
            owner=self.unlimited_user,
            is_internal_store=True,
        )
        OrganizationMembership.objects.create(
            organization=self.unlimited_org,
            user=self.unlimited_user,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        unlim_sub = get_or_create_subscription(self.unlimited_org)
        unlim_sub.plan = self.unlimited_plan
        unlim_sub.save(update_fields=["plan"])

    def test_compute_plan_quota_metrics_boundaries_and_bottlenecks(self):
        # 1. Both unlimited
        self.assertEqual(
            compute_plan_quota_metrics(
                active_products_count=12,
                max_active_products=None,
                ai_credits_balance=None,
                monthly_ai_credits=None,
            ),
            {
                "plan_quota_used_pct": None,
                "plan_quota_products_used_pct": None,
                "plan_quota_ai_used_pct": None,
                "plan_quota_bottleneck": None,
                "plan_quota_level": "unlimited",
                "show_intake_quota_bar": False,
            },
        )

        # 2. Zero used -> normal, no bottleneck, intake hidden
        zero = compute_plan_quota_metrics(
            active_products_count=0,
            max_active_products=50,
            ai_credits_balance=100,
            monthly_ai_credits=100,
        )
        self.assertEqual(zero["plan_quota_used_pct"], 0)
        self.assertIsNone(zero["plan_quota_bottleneck"])
        self.assertEqual(zero["plan_quota_level"], "normal")
        self.assertFalse(zero["show_intake_quota_bar"])

        # 3. Surplus bonus credits -> 0% AI used
        surplus = compute_plan_quota_metrics(
            active_products_count=0,
            max_active_products=50,
            ai_credits_balance=150,
            monthly_ai_credits=100,
        )
        self.assertEqual(surplus["plan_quota_ai_used_pct"], 0)
        self.assertEqual(surplus["plan_quota_used_pct"], 0)

        # 4. Partial clamping prevents false 0% or false 100%
        nearly_empty = compute_plan_quota_metrics(
            active_products_count=1,
            max_active_products=500,
            ai_credits_balance=500,
            monthly_ai_credits=500,
        )
        self.assertEqual(nearly_empty["plan_quota_products_used_pct"], 1)
        self.assertEqual(nearly_empty["plan_quota_used_pct"], 1)
        self.assertEqual(nearly_empty["plan_quota_bottleneck"], "products")

        nearly_full = compute_plan_quota_metrics(
            active_products_count=999,
            max_active_products=1000,
            ai_credits_balance=1,
            monthly_ai_credits=500,
        )
        self.assertEqual(nearly_full["plan_quota_products_used_pct"], 99)
        self.assertEqual(nearly_full["plan_quota_ai_used_pct"], 99)
        self.assertEqual(nearly_full["plan_quota_used_pct"], 99)
        self.assertEqual(nearly_full["plan_quota_bottleneck"], "both")
        self.assertEqual(nearly_full["plan_quota_level"], "low")
        self.assertTrue(nearly_full["show_intake_quota_bar"])

        # 5. Exact Direction C threshold boundary: 66% vs 67% vs 79% vs 80% vs 100%
        at_66 = compute_plan_quota_metrics(
            active_products_count=33,
            max_active_products=50,
            ai_credits_balance=100,
            monthly_ai_credits=100,
        )
        self.assertEqual(at_66["plan_quota_used_pct"], 66)
        self.assertEqual(at_66["plan_quota_level"], "normal")
        self.assertFalse(at_66["show_intake_quota_bar"])

        at_67 = compute_plan_quota_metrics(
            active_products_count=0,
            max_active_products=50,
            ai_credits_balance=33,
            monthly_ai_credits=100,
        )
        self.assertEqual(at_67["plan_quota_used_pct"], 67)
        self.assertEqual(at_67["plan_quota_bottleneck"], "ai")
        self.assertEqual(at_67["plan_quota_level"], "notice")
        self.assertTrue(at_67["show_intake_quota_bar"])

        at_79 = compute_plan_quota_metrics(
            active_products_count=0,
            max_active_products=50,
            ai_credits_balance=21,
            monthly_ai_credits=100,
        )
        self.assertEqual(at_79["plan_quota_used_pct"], 79)
        self.assertEqual(at_79["plan_quota_level"], "notice")

        at_80 = compute_plan_quota_metrics(
            active_products_count=40,
            max_active_products=50,
            ai_credits_balance=80,
            monthly_ai_credits=100,
        )
        self.assertEqual(at_80["plan_quota_used_pct"], 80)
        self.assertEqual(at_80["plan_quota_bottleneck"], "products")
        self.assertEqual(at_80["plan_quota_level"], "low")

        at_100_ai = compute_plan_quota_metrics(
            active_products_count=10,
            max_active_products=50,
            ai_credits_balance=0,
            monthly_ai_credits=100,
        )
        self.assertEqual(at_100_ai["plan_quota_used_pct"], 100)
        self.assertEqual(at_100_ai["plan_quota_bottleneck"], "ai")
        self.assertEqual(at_100_ai["plan_quota_level"], "exhausted")

        # 6. Single-axis unlimited + zero cap
        single_products = compute_plan_quota_metrics(
            active_products_count=45,
            max_active_products=50,
            ai_credits_balance=None,
            monthly_ai_credits=None,
        )
        self.assertEqual(single_products["plan_quota_used_pct"], 90)
        self.assertEqual(single_products["plan_quota_bottleneck"], "products")
        self.assertEqual(single_products["plan_quota_level"], "low")

        single_ai = compute_plan_quota_metrics(
            active_products_count=12,
            max_active_products=None,
            ai_credits_balance=20,
            monthly_ai_credits=100,
        )
        self.assertEqual(single_ai["plan_quota_used_pct"], 80)
        self.assertIsNone(single_ai["plan_quota_products_used_pct"])
        self.assertEqual(single_ai["plan_quota_ai_used_pct"], 80)
        self.assertEqual(single_ai["plan_quota_bottleneck"], "ai")
        self.assertEqual(single_ai["plan_quota_level"], "low")
        self.assertTrue(single_ai["show_intake_quota_bar"])

        zero_cap = compute_plan_quota_metrics(
            active_products_count=0,
            max_active_products=50,
            ai_credits_balance=0,
            monthly_ai_credits=0,
        )
        self.assertEqual(zero_cap["plan_quota_used_pct"], 100)
        self.assertEqual(zero_cap["plan_quota_bottleneck"], "ai")

    def test_snapshot_query_budget_and_direction_c_rendering_across_levels(self):
        # Populate Subscription + OrganizationFeatureOverride lookup stays at exact 3 queries
        OrganizationFeatureOverride.objects.create(organization=self.org)
        with self.assertNumQueries(3):
            snap = get_entitlement_snapshot(self.org)
        self.assertEqual(snap["plan_quota_used_pct"], 0)
        self.assertEqual(snap["ai_capacity_percent"], 100)

        self.client.force_login(self.owner)
        dash_url = reverse("inventory:dashboard")
        intake_url = reverse("inventory:intake")
        account_url = reverse("inventory:account_dashboard")

        # Level: normal (20% products, 0% AI) -> dashboard visible, intake hidden, 0 navbar pills
        for i in range(10):
            Product.objects.create(organization=self.org, raw_note=f"Item {i}")

        dash_normal = self.client.get(dash_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(dash_normal, 'id="dashboardPlanQuotaBar"')
        self.assertContains(dash_normal, 'data-quota-level="normal"')
        self.assertContains(dash_normal, "20% used")
        self.assertContains(dash_normal, f'href="{account_url}"')
        self.assertNotContains(dash_normal, 'id="saasUsageStrip"')
        self.assertNotContains(dash_normal, 'id="dashboardAiGauge"')
        self.assertNotContains(dash_normal, 'id="navProductQuotaPill"')
        self.assertNotContains(dash_normal, 'id="navAiCapacityAlert"')
        self.assertNotContains(dash_normal, 'id="mobileDrawerAiGauge"')

        intake_normal = self.client.get(intake_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertNotContains(intake_normal, 'id="intakePlanQuotaBar"')
        self.assertNotContains(intake_normal, 'id="navProductQuotaPill"')

        # Level: notice (67% AI) -> both dashboard & intake show notice bar, no warning hint
        self.sub.ai_credits_balance = 33
        self.sub.save(update_fields=["ai_credits_balance"])

        dash_notice = self.client.get(dash_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(dash_notice, 'data-quota-level="notice"')
        self.assertContains(dash_notice, "67% used")
        self.assertNotContains(dash_notice, "almost reached")

        intake_notice = self.client.get(intake_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(intake_notice, 'id="intakePlanQuotaBar"')
        self.assertContains(intake_notice, 'data-quota-level="notice"')
        self.assertContains(intake_notice, "67% used")

        # Level: low (85% AI bottleneck) -> amber hint in EN & ES
        self.sub.ai_credits_balance = 15
        self.sub.save(update_fields=["ai_credits_balance"])
        intake_low = self.client.get(intake_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(intake_low, 'data-quota-level="low"')
        self.assertContains(intake_low, 'data-quota-bottleneck="ai"')
        self.assertContains(intake_low, "85% used")
        self.assertContains(intake_low, "Monthly AI capacity almost reached.")

        intake_low_es = self.client.get(intake_url, HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(intake_low_es, "Cuota del plan")
        self.assertContains(intake_low_es, "85% usada")
        self.assertContains(intake_low_es, "Capacidad mensual de IA casi al límite.")

        # Level: exhausted (AI = 100%)
        self.sub.ai_credits_balance = 0
        self.sub.save(update_fields=["ai_credits_balance"])
        intake_exhausted_ai = self.client.get(intake_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(intake_exhausted_ai, 'data-quota-level="exhausted"')
        self.assertContains(intake_exhausted_ai, "Monthly AI limit reached. Manual saving still works.")

        # Level: low (Products = 84%, AI = 0%) & low (both tied = 84%)
        self.sub.ai_credits_balance = 100
        self.sub.save(update_fields=["ai_credits_balance"])
        for i in range(10, 42):
            Product.objects.create(organization=self.org, raw_note=f"LowProd {i}", status=ProductStatus.DRAFT)
        dash_low_prod = self.client.get(dash_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(dash_low_prod, 'data-quota-level="low"')
        self.assertContains(dash_low_prod, 'data-quota-bottleneck="products"')
        self.assertContains(dash_low_prod, "84% used")
        self.assertContains(dash_low_prod, "Catalog almost full.")

        self.sub.ai_credits_balance = 16
        self.sub.save(update_fields=["ai_credits_balance"])
        intake_low_both = self.client.get(intake_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(intake_low_both, 'data-quota-level="low"')
        self.assertContains(intake_low_both, 'data-quota-bottleneck="both"')
        self.assertContains(intake_low_both, "Approaching your plan limit.")

        # Level: exhausted (Products = 100%, AI recovered)
        self.sub.ai_credits_balance = 100
        self.sub.save(update_fields=["ai_credits_balance"])
        for i in range(42, 50):
            Product.objects.create(organization=self.org, raw_note=f"Cap {i}", status=ProductStatus.DRAFT)
        dash_exhausted_prod = self.client.get(dash_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(dash_exhausted_prod, 'data-quota-bottleneck="products"')
        self.assertContains(dash_exhausted_prod, "Catalog full. Mark sold items to free space.")

        # Level: exhausted (both = 100%) -> combined message
        self.sub.ai_credits_balance = 0
        self.sub.save(update_fields=["ai_credits_balance"])
        intake_exhausted_both = self.client.get(intake_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(intake_exhausted_both, 'data-quota-bottleneck="both"')
        self.assertContains(intake_exhausted_both, "Plan quota reached. Manage your plan or mark sold items.")

        # Detailed /account/ cards remain intact
        account_resp = self.client.get(account_url, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(account_resp, 'id="accountAiCapacityCard"')
        self.assertContains(account_resp, "50 / 50")

    def test_unlimited_organization_renders_no_quota_bar(self):
        self.client.force_login(self.unlimited_user)
        for url in (reverse("inventory:dashboard"), reverse("inventory:intake")):
            resp = self.client.get(url, HTTP_ACCEPT_LANGUAGE="en")
            self.assertEqual(resp.status_code, 200)
            self.assertNotContains(resp, 'id="dashboardPlanQuotaBar"')
            self.assertNotContains(resp, 'id="intakePlanQuotaBar"')
            self.assertNotContains(resp, 'id="navProductQuotaPill"')
            self.assertNotContains(resp, 'id="navAiCapacityAlert"')
