from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from inventory.models import (
    AICreditLedger,
    Organization,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    Product,
    ProductImage,
    ProductStatus,
    SubscriptionStatus,
    get_default_organization,
)
from inventory.services.ai_service import AIServiceError
from inventory.services.entitlements_service import (
    InsufficientCreditsError,
    QuotaExceededError,
    check_product_quota,
    consume_credits,
    get_action_credit_cost,
    get_entitlement_snapshot,
    get_limit,
    get_or_create_subscription,
    grant_credits,
    has_feature,
    refund_credits,
)
from tests.helpers import make_test_image_bytes

User = get_user_model()


class EntitlementsAndCreditsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_default = get_default_organization()
        cls.org_trial = Organization.objects.create(name="Trial Shop", slug="trial-shop")
        cls.owner_trial = User.objects.create_user(
            username="owner_trial", email="trial@example.com", password="pw"
        )
        OrganizationMembership.objects.create(
            organization=cls.org_trial,
            user=cls.owner_trial,
            role=OrganizationRole.OWNER,
        )

    def test_default_plans_and_tenant_one_seeded_correctly(self):
        self.assertTrue(Plan.objects.filter(code="basic", is_default=True).exists())
        self.assertTrue(Plan.objects.filter(code="free-trial", is_default=False, is_public=False).exists())
        self.assertTrue(Plan.objects.filter(code="solo-pro").exists())
        self.assertTrue(Plan.objects.filter(code="shop-team").exists())
        self.assertTrue(Plan.objects.filter(code="unlimited", is_unlimited=True).exists())

        sub_one = get_or_create_subscription(self.org_default)
        self.assertEqual(sub_one.plan.code, "unlimited")
        self.assertTrue(has_feature(self.org_default, "ai_pricing"))
        self.assertTrue(has_feature(self.org_default, "inventory_pallets"))
        self.assertIsNone(get_limit(self.org_default, "max_active_products"))

        sub_trial = get_or_create_subscription(self.org_trial)
        self.assertEqual(sub_trial.plan.code, "basic")
        self.assertEqual(get_limit(self.org_trial, "max_active_products"), 50)
        self.assertEqual(get_limit(self.org_trial, "monthly_ai_credits"), 100)
        self.assertEqual(sub_trial.ai_credits_balance, 100)
        self.assertFalse(has_feature(self.org_trial, "ai_pricing"))
        self.assertFalse(has_feature(self.org_trial, "inventory_pallets"))

    def test_seed_saas_plans_management_command_is_idempotent(self):
        out = StringIO()
        call_command("seed_saas_plans", stdout=out)
        self.assertIn("basic", out.getvalue())
        self.assertEqual(Plan.objects.count(), 5)

    def test_overrides_take_precedence_over_plan_flags_limits_and_weights(self):
        get_or_create_subscription(self.org_trial)
        OrganizationFeatureOverride.objects.create(
            organization=self.org_trial,
            feature_flags_override={"ai_pricing": True, "inventory_pallets": True},
            max_active_products_override=75,
            monthly_ai_credits_override=250,
            credit_weights_override={"intake_identify": 2, "web_search_research": 5},
        )
        self.assertTrue(has_feature(self.org_trial, "ai_pricing"))
        self.assertTrue(has_feature(self.org_trial, "inventory_pallets"))
        self.assertFalse(has_feature(self.org_trial, "ai_web_search"))
        self.assertEqual(get_limit(self.org_trial, "max_active_products"), 75)
        self.assertEqual(get_limit(self.org_trial, "monthly_ai_credits"), 250)
        self.assertEqual(get_action_credit_cost(self.org_trial, "intake_identify"), 2)
        self.assertEqual(get_action_credit_cost(self.org_trial, "web_search_research"), 5)
        self.assertEqual(get_action_credit_cost(self.org_trial, "copywriting"), 1)

    def test_atomic_credit_consumption_refund_and_grant_ledger(self):
        sub = get_or_create_subscription(self.org_trial)
        self.assertEqual(sub.ai_credits_balance, 100)

        cost, rem = consume_credits(self.org_trial, "intake_identify", user=self.owner_trial)
        self.assertEqual(cost, 1)
        self.assertEqual(rem, 99)

        cost2, rem2 = consume_credits(self.org_trial, "web_search_research", user=self.owner_trial)
        self.assertEqual(cost2, 3)
        self.assertEqual(rem2, 96)

        rem3 = refund_credits(self.org_trial, 3, user=self.owner_trial, reason="api_timeout")
        self.assertEqual(rem3, 99)

        rem4 = grant_credits(self.org_trial, 25, user=self.owner_trial, reason="beta_bonus")
        self.assertEqual(rem4, 124)

        self.assertEqual(AICreditLedger.objects.filter(organization=self.org_trial).count(), 4)

        grant_credits(self.org_trial, -1000, user=self.owner_trial, reason="zero_floor")
        with self.assertRaises(InsufficientCreditsError):
            consume_credits(self.org_trial, "copywriting", user=self.owner_trial)

    def test_active_product_quota_excludes_sold_and_deleted_products(self):
        get_or_create_subscription(self.org_trial)
        Product.objects.bulk_create(
            [
                Product(organization=self.org_trial, raw_note=f"Item {i}", status=ProductStatus.DRAFT)
                for i in range(50)
            ]
        )
        # Sold and erased products must not count toward the 50-item active cap
        sold_prod = Product.objects.create(
            organization=self.org_trial,
            raw_note="Sold item",
            status=ProductStatus.SOLD,
            is_sold=True,
        )
        erased_prod = Product.objects.create(
            organization=self.org_trial,
            raw_note="Erased item",
            status=ProductStatus.DRAFT,
            is_deleted=True,
        )
        self.assertTrue(sold_prod.is_sold)
        self.assertTrue(erased_prod.is_deleted)

        with self.assertRaises(QuotaExceededError):
            check_product_quota(self.org_trial)

        self.client.force_login(self.owner_trial)
        resp = self.client.post(
            reverse("inventory:intake"),
            {
                "raw_note": "51st active item",
                "origin": "",
                "images": SimpleUploadedFile("p.webp", make_test_image_bytes(), content_type="image/webp"),
            },
        )
        self.assertEqual(resp.status_code, 402)
        self.assertEqual(
            Product.objects.for_organization(self.org_trial).filter(is_deleted=False, is_sold=False).count(),
            50,
        )

        # Restoring an erased item while at capacity is blocked with 402
        restore_resp = self.client.post(
            reverse("inventory:product_restore", kwargs={"pk": erased_prod.pk}),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(restore_resp.status_code, 402)
        erased_prod.refresh_from_db()
        self.assertTrue(erased_prod.is_deleted)

        # Marking one product sold frees capacity for the erased item to be restored
        first_item = Product.objects.for_organization(self.org_trial).filter(is_deleted=False, is_sold=False).first()
        first_item.is_sold = True
        first_item.save()
        ok_restore = self.client.post(reverse("inventory:product_restore", kwargs={"pk": erased_prod.pk}))
        self.assertEqual(ok_restore.status_code, 302)
        erased_prod.refresh_from_db()
        self.assertFalse(erased_prod.is_deleted)

    @patch("inventory.views.identify_intake_product")
    def test_intake_identify_enforces_credits_pricing_flag_and_refunds_on_failure(self, mock_identify):
        get_or_create_subscription(self.org_trial)
        self.client.force_login(self.owner_trial)

        mock_identify.return_value = {
            "success": True,
            "identified_title": "Nintendo Switch OLED",
            "estimated_retail_price": 349.0,
            "estimated_resale_price": 230.0,
        }
        img = SimpleUploadedFile("switch.webp", make_test_image_bytes(), content_type="image/webp")
        resp = self.client.post(reverse("inventory:intake_identify"), {"images": img, "raw_note": "mint"})
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["success"])
        self.assertIsNone(payload["estimated_retail_price"])
        self.assertIsNone(payload["estimated_resale_price"])
        self.assertTrue(payload["pricing_locked"])
        self.assertEqual(payload["ai_credits_remaining"], 99)

        # Failed AI identification automatically refunds credit
        mock_identify.return_value = {"success": False, "error": "Gemini upstream error"}
        img2 = SimpleUploadedFile("switch2.webp", make_test_image_bytes(), content_type="image/webp")
        fail_resp = self.client.post(reverse("inventory:intake_identify"), {"images": img2, "raw_note": "mint"})
        self.assertEqual(fail_resp.status_code, 200)
        self.assertEqual(fail_resp.json()["ai_credits_remaining"], 99)

        # Exhaust credits -> 402 without calling Gemini
        grant_credits(self.org_trial, -99, user=self.owner_trial)
        mock_identify.reset_mock()
        img3 = SimpleUploadedFile("switch3.webp", make_test_image_bytes(), content_type="image/webp")
        blocked_resp = self.client.post(reverse("inventory:intake_identify"), {"images": img3})
        self.assertEqual(blocked_resp.status_code, 402)
        self.assertEqual(blocked_resp.json()["code"], "insufficient_credits")
        mock_identify.assert_not_called()

    @patch("inventory.services.ai_service.generate_product_listing")
    def test_generate_ai_and_pallets_and_compliance_gate_enforcement(self, mock_generate):
        get_or_create_subscription(self.org_trial)
        prod = Product.objects.create(organization=self.org_trial, raw_note="Vintage lamp")
        self.client.force_login(self.owner_trial)

        # Locked pallets & compliance & web search return 403 without consuming credits
        self.assertEqual(self.client.get(reverse("inventory:pallets")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("inventory:product_verify_compliance", kwargs={"pk": prod.pk})).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("inventory:generate_ai", kwargs={"pk": prod.pk}),
                {"use_web_search": "1"},
            ).status_code,
            403,
        )
        mock_generate.assert_not_called()

        # Standard copywriting works and refunds credit on AIServiceError
        mock_generate.side_effect = AIServiceError("Gemini quota exhausted")
        resp = self.client.post(reverse("inventory:generate_ai", kwargs={"pk": prod.pk}))
        self.assertEqual(resp.status_code, 302)
        sub = get_or_create_subscription(self.org_trial)
        self.assertEqual(sub.ai_credits_balance, 100)

        # Verify org_entitlements exposed in dashboard context
        dash_resp = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertIsNotNone(dash_resp.context["org_entitlements"])
        self.assertEqual(dash_resp.context["org_entitlements"]["ai_credits_balance"], 100)

        # HTML denied page renders styled HTML instead of raw text/plain
        pallets_resp = self.client.get(reverse("inventory:pallets"))
        self.assertEqual(pallets_resp.status_code, 403)
        self.assertIn("text/html", pallets_resp["Content-Type"])
        self.assertContains(pallets_resp, "Pro Feature Required", status_code=403)

    def test_max_photos_override_enforced_on_upload_and_snapshot_query_budget(self):
        get_or_create_subscription(self.org_trial)
        OrganizationFeatureOverride.objects.create(
            organization=self.org_trial,
            max_photos_per_product_override=2,
        )
        prod = Product.objects.create(organization=self.org_trial, raw_note="Camera")
        for idx in range(2):
            ProductImage.objects.create(
                product=prod,
                image=SimpleUploadedFile(f"p{idx}.webp", make_test_image_bytes(), content_type="image/webp"),
                order=idx,
            )

        self.client.force_login(self.owner_trial)
        upload_resp = self.client.post(
            reverse("inventory:product_upload_images", kwargs={"pk": prod.pk}),
            {
                "images": SimpleUploadedFile("p3.webp", make_test_image_bytes(), content_type="image/webp"),
            },
        )
        self.assertEqual(upload_resp.status_code, 402)
        self.assertEqual(prod.images.count(), 2)

        # Snapshot executes compactly in <= 4 queries (instead of ~33)
        with self.assertNumQueries(3):
            snapshot = get_entitlement_snapshot(self.org_trial)
            self.assertEqual(snapshot["max_photos_per_product"], 2)

        # Canceled subscription blocks features & consume_credits
        sub = get_or_create_subscription(self.org_trial)
        sub.status = SubscriptionStatus.CANCELED
        sub.save(update_fields=["status"])
        self.assertFalse(has_feature(self.org_trial, "ai_pricing"))
        with self.assertRaises(InsufficientCreditsError):
            consume_credits(self.org_trial, "intake_identify", user=self.owner_trial)

    def test_phase_60p_ai_listing_metrics_fuel_gauge_and_quiet_navbar(self):
        from inventory.services.entitlements_service import compute_ai_listing_metrics

        # 1. Pure metric helper edge cases
        self.assertEqual(
            compute_ai_listing_metrics(100, 100),
            {
                "standard_listing_cost": 2,
                "estimated_monthly_ai_listings": 50,
                "estimated_remaining_ai_listings": 50,
                "ai_capacity_percent": 100,
                "ai_capacity_level": "healthy",
            },
        )
        self.assertEqual(compute_ai_listing_metrics(1, 500)["ai_capacity_percent"], 1)
        self.assertEqual(compute_ai_listing_metrics(1, 500)["ai_capacity_level"], "low")
        self.assertEqual(compute_ai_listing_metrics(1, 100)["estimated_remaining_ai_listings"], 0)
        self.assertEqual(compute_ai_listing_metrics(1, 100)["ai_capacity_percent"], 1)
        self.assertEqual(compute_ai_listing_metrics(150, 100)["ai_capacity_percent"], 100)
        self.assertEqual(compute_ai_listing_metrics(150, 100)["ai_capacity_level"], "healthy")
        self.assertEqual(compute_ai_listing_metrics(50, 0)["ai_capacity_percent"], 0)
        self.assertEqual(compute_ai_listing_metrics(50, 0)["ai_capacity_level"], "exhausted")
        self.assertEqual(compute_ai_listing_metrics(20, 100)["ai_capacity_level"], "low")
        self.assertEqual(compute_ai_listing_metrics(21, 100)["ai_capacity_level"], "healthy")
        self.assertEqual(compute_ai_listing_metrics(0, 100)["ai_capacity_level"], "exhausted")
        self.assertEqual(compute_ai_listing_metrics(0, 0)["ai_capacity_level"], "exhausted")
        self.assertEqual(compute_ai_listing_metrics(None, None)["ai_capacity_level"], "unlimited")
        custom = compute_ai_listing_metrics(120, 120, {"intake_identify": 2, "copywriting": 2})
        self.assertEqual(custom["standard_listing_cost"], 4)
        self.assertEqual(custom["estimated_monthly_ai_listings"], 30)

        # 2. Normal usage (< 67%): navbar stays clean, dashboard renders unified % used bar, intake omits quota bar
        from django.contrib.auth.models import Group

        managers_group, _ = Group.objects.get_or_create(name="managers")
        self.owner_trial.groups.add(managers_group)
        trial_plan = Plan.objects.get(code="free-trial")
        team_plan = Plan.objects.get(code="shop-team")

        sub = get_or_create_subscription(self.org_trial)
        prod = Product.objects.create(organization=self.org_trial, raw_note="Lamp")
        self.client.force_login(self.owner_trial)

        dash_healthy = self.client.get(reverse("inventory:dashboard"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(dash_healthy.status_code, 200)
        self.assertNotContains(dash_healthy, 'id="navAiCreditsPill"')
        self.assertNotContains(dash_healthy, 'id="navAiCapacityAlert"')
        self.assertNotContains(dash_healthy, 'id="navProductQuotaPill"')
        self.assertNotContains(dash_healthy, 'id="mobileDrawerAiGauge"')
        self.assertContains(dash_healthy, 'id="dashboardPlanQuotaBar"')
        self.assertContains(dash_healthy, "2% used")

        intake_resp = self.client.get(reverse("inventory:intake"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(intake_resp.status_code, 200)
        self.assertNotContains(intake_resp, 'id="intakeCreditCostPill"')
        self.assertNotContains(intake_resp, 'id="intakePlanQuotaBar"')

        # Team Web Research shows non-numeric Deep AI cue
        sub.plan = team_plan
        sub.ai_credits_balance = 2000
        sub.save(update_fields=["plan", "ai_credits_balance"])
        detail_team = self.client.get(
            reverse("inventory:product_detail", kwargs={"pk": prod.pk}),
            HTTP_ACCEPT_LANGUAGE="en",
        )
        self.assertContains(detail_team, "Deep AI")

        # 3. Low capacity (85% used): unified dashboard + intake bars render amber hint, navbar stays clean
        sub.plan = trial_plan
        sub.ai_credits_balance = 15
        sub.save(update_fields=["plan", "ai_credits_balance"])
        dash_low = self.client.get(reverse("inventory:dashboard"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertNotContains(dash_low, 'id="navAiCapacityAlert"')
        self.assertContains(dash_low, 'id="dashboardPlanQuotaBar"')
        self.assertContains(dash_low, "85% used")
        intake_low = self.client.get(reverse("inventory:intake"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(intake_low, 'id="intakePlanQuotaBar"')
        self.assertContains(intake_low, "85% used")

        # 4. Exhausted (100% used): unified bar states manual saving works, denied HTML page reassures manual editing
        sub.ai_credits_balance = 0
        sub.save(update_fields=["ai_credits_balance"])
        dash_zero = self.client.get(reverse("inventory:dashboard"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(dash_zero, "100% used")
        self.assertContains(dash_zero, "Monthly AI limit reached. Manual saving still works.")

        denied_resp = self.client.post(
            reverse("inventory:generate_ai", kwargs={"pk": prod.pk}),
            HTTP_ACCEPT_LANGUAGE="en",
        )
        self.assertEqual(denied_resp.status_code, 402)
        self.assertContains(denied_resp, "Monthly AI capacity reached", status_code=402)
        self.assertContains(
            denied_resp,
            "Manual editing, photos, and inventory tracking stay 100% unlimited.",
            status_code=402,
        )
        self.assertContains(denied_resp, "View Plan & Capacity", status_code=402)

    def test_migration_0040_updates_legacy_free_trial_copy_idempotently_and_preserves_custom(self):
        import importlib

        from django.apps import apps

        mig_0040 = importlib.import_module("inventory.migrations.0040_update_plan_ai_listings_copy")
        free_trial = Plan.objects.get(code="free-trial")
        free_trial.description = "Lightweight, direct tool with 50 active products and 100 monthly AI credits."
        free_trial.description_es = "Herramienta ligera y directa con 50 productos activos y 100 créditos de IA al mes."
        free_trial.save(update_fields=["description", "description_es"])

        # Run twice -> updates once, idempotent on second run
        mig_0040.update_free_trial_ai_listings_copy(apps, None)
        free_trial.refresh_from_db()
        self.assertIn("up to ~50 AI listings per month", free_trial.description)
        self.assertIn("hasta ~50 anuncios con IA al mes", free_trial.description_es)

        mig_0040.update_free_trial_ai_listings_copy(apps, None)
        free_trial.refresh_from_db()
        self.assertIn("up to ~50 AI listings per month", free_trial.description)

        # Custom admin descriptions are preserved untouched
        free_trial.description = "Custom operator description"
        free_trial.description_es = "Descripción personalizada"
        free_trial.save(update_fields=["description", "description_es"])
        mig_0040.update_free_trial_ai_listings_copy(apps, None)
        free_trial.refresh_from_db()
        self.assertEqual(free_trial.description, "Custom operator description")
        self.assertEqual(free_trial.description_es, "Descripción personalizada")

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_trial_exhausted_snapshot_and_quota_bar_and_denied_copy(self):
        from django.contrib.auth import get_user_model

        from inventory.models import (
            BillingProvider,
            Organization,
            OrganizationApprovalStatus,
            OrganizationMembership,
            OrganizationRole,
            SubscriptionStatus,
        )
        from inventory.services.entitlements_service import get_entitlement_snapshot, get_or_create_subscription

        User = get_user_model()
        owner = User.objects.create_user(username="trial_bar@shop.es", email="trial_bar@shop.es", password="pw")
        org = Organization.objects.create(
            name="Trial Bar Shop",
            slug="trial-bar-shop",
            owner=owner,
            is_internal_store=False,
            is_active=True,
            approval_status=OrganizationApprovalStatus.APPROVED,
        )
        OrganizationMembership.objects.create(
            organization=org,
            user=owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        basic_plan = Plan.objects.get(code="basic")
        sub = get_or_create_subscription(org)
        sub.plan = basic_plan
        sub.billing_provider = BillingProvider.STRIPE
        sub.stripe_subscription_id = "sub_trial_bar_1"
        sub.status = SubscriptionStatus.TRIALING
        sub.ai_credits_balance = 0
        sub.save()

        snap = get_entitlement_snapshot(org)
        self.assertTrue(snap["can_end_trial_early"])
        self.assertTrue(snap["trial_credits_exhausted"])

        self.client.force_login(owner)
        self.client.cookies["django_language"] = "en"
        dash = self.client.get(reverse("inventory:dashboard"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(dash.status_code, 200)
        self.assertContains(
            dash,
            "Trial AI limit reached. Manual saving stays unlimited; activate the full plan on Account to unlock monthly credits.",
        )

        prod = Product.objects.create(
            organization=org,
            raw_note="Vintage lamp test",
            created_by=owner,
        )
        denied = self.client.post(
            reverse("inventory:generate_ai", kwargs={"pk": prod.pk}),
            HTTP_ACCEPT_LANGUAGE="en",
        )
        self.assertEqual(denied.status_code, 402)
        self.assertContains(
            denied,
            "Trial AI credits used up. Manual editing stays unlimited; workspace managers can activate the full plan on Account to unlock monthly AI credits immediately.",
            status_code=402,
        )
