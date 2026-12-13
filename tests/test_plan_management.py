from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from inventory.models import (
    AICreditLedger,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    Subscription,
    SubscriptionStatus,
    get_default_organization,
)
from inventory.services.entitlements_service import (
    get_action_credit_cost,
    get_default_plan,
    get_limit,
    get_or_create_subscription,
    has_feature,
    seed_default_plans,
)
from inventory.services.plan_service import (
    PlanValidationError,
    clone_plan,
    create_plan,
    set_default_plan,
    set_plan_active,
    set_plan_public,
)

User = get_user_model()


class PlanManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_default = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="plan_superadmin",
            email="plansuper@example.com",
            password="pw",
        )
        cls.saas_org = Organization.objects.create(name="Beta Shop", slug="beta-shop")
        cls.saas_owner = User.objects.create_user(
            username="betaowner@example.com",
            email="betaowner@example.com",
            password="pw",
            is_staff=False,
        )
        cls.saas_org.owner = cls.saas_owner
        cls.saas_org.save(update_fields=["owner"])
        OrganizationMembership.objects.create(
            organization=cls.saas_org,
            user=cls.saas_owner,
            role=OrganizationRole.OWNER,
        )
        get_or_create_subscription(cls.saas_org)

    def test_seeded_phased_rollout_defaults_and_non_clobbering_seed(self):
        basic = Plan.objects.get(code="basic")
        free_trial = Plan.objects.get(code="free-trial")
        solo_pro = Plan.objects.get(code="solo-pro")
        shop_team = Plan.objects.get(code="shop-team")
        unlimited = Plan.objects.get(code="unlimited")

        self.assertTrue(basic.is_active)
        self.assertTrue(basic.is_public)
        self.assertTrue(basic.is_default)
        self.assertTrue(free_trial.is_active)
        self.assertFalse(free_trial.is_public)
        self.assertFalse(free_trial.is_default)

        self.assertFalse(solo_pro.is_active)
        self.assertFalse(solo_pro.is_public)
        self.assertFalse(shop_team.is_active)
        self.assertFalse(shop_team.is_public)

        self.assertTrue(unlimited.is_active)
        self.assertFalse(unlimited.is_public)
        self.assertTrue(unlimited.is_unlimited)

        # Modify a canonical plan at runtime and ensure plain seed_default_plans preserves edits
        basic.monthly_ai_credits = 150
        basic.save(update_fields=["monthly_ai_credits"])
        seed_default_plans()
        basic.refresh_from_db()
        self.assertEqual(basic.monthly_ai_credits, 150)

        # Explicit --reset restores shipped defaults
        call_command("seed_saas_plans", reset=True, stdout=StringIO())
        basic.refresh_from_db()
        self.assertEqual(basic.monthly_ai_credits, 100)

    def test_get_default_plan_honors_active_is_default_first(self):
        solo_pro = Plan.objects.get(code="solo-pro")
        set_plan_active(solo_pro, active=True)
        set_default_plan(solo_pro)

        resolved = get_default_plan(is_internal_store=False)
        self.assertEqual(resolved.code, "solo-pro")

        internal = get_default_plan(is_internal_store=True)
        self.assertEqual(internal.code, "unlimited")

    def test_non_superadmin_gets_403_and_post_endpoints_enforce_405(self):
        free_trial = Plan.objects.get(code="free-trial")
        self.client.force_login(self.saas_owner)

        for route in (
            reverse("inventory:platform_admin_plans"),
            reverse("inventory:platform_admin_plan_create"),
            reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": free_trial.pk}),
        ):
            self.assertEqual(self.client.get(route).status_code, 403)

        for post_route in (
            reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": free_trial.pk}),
            reverse("inventory:platform_admin_plan_toggle_public", kwargs={"plan_id": free_trial.pk}),
            reverse("inventory:platform_admin_plan_set_default", kwargs={"plan_id": free_trial.pk}),
            reverse("inventory:platform_admin_plan_clone", kwargs={"plan_id": free_trial.pk}),
        ):
            self.assertEqual(self.client.post(post_route, {}).status_code, 403)

        self.client.force_login(self.superadmin)
        for post_route in (
            reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": free_trial.pk}),
            reverse("inventory:platform_admin_plan_toggle_public", kwargs={"plan_id": free_trial.pk}),
            reverse("inventory:platform_admin_plan_set_default", kwargs={"plan_id": free_trial.pk}),
            reverse("inventory:platform_admin_plan_clone", kwargs={"plan_id": free_trial.pk}),
        ):
            self.assertEqual(self.client.get(post_route).status_code, 405)

    def test_superadmin_can_create_edit_and_clone_plan_without_json(self):
        self.client.force_login(self.superadmin)

        # Validation error preserves submitted form input cleanly
        bad_resp = self.client.post(
            reverse("inventory:platform_admin_plan_create"),
            {
                "code": "INVALID CODE!",
                "name": "VIP Beta",
                "name_es": "Beta VIP",
                "monthly_price_eur": "29.50",
                "max_active_products": "300",
                "monthly_ai_credits": "400",
                "max_photos_per_product": "8",
                "max_seats": "2",
                "display_order": "15",
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, "VIP Beta")

        # Valid plan creation including Spanish decimal comma normalization
        create_resp = self.client.post(
            reverse("inventory:platform_admin_plan_create"),
            {
                "code": "vip-beta",
                "name": "VIP Beta",
                "name_es": "Beta VIP",
                "description": "Invite-only reseller workspace.",
                "description_es": "Espacio para revendedores invitados.",
                "monthly_price_eur": "29,50",
                "stripe_price_id": "price_vip_123",
                "max_active_products": "300",
                "monthly_ai_credits": "450",
                "max_photos_per_product": "8",
                "max_seats": "3",
                "display_order": "15",
                "weight_intake_identify": "2",
                "weight_copywriting": "1",
                "weight_verify_compliance": "1",
                "weight_web_search_research": "5",
                "flag_ai_pricing": "1",
                "flag_ai_web_search": "1",
                "is_active": "1",
            },
        )
        self.assertRedirects(create_resp, reverse("inventory:platform_admin_plans"))

        vip = Plan.objects.get(code="vip-beta")
        self.assertTrue(vip.is_active)
        self.assertFalse(vip.is_public)
        self.assertEqual(vip.monthly_price_eur, Decimal("29.50"))
        self.assertEqual(vip.name_es, "Beta VIP")
        self.assertEqual(vip.credit_weights["intake_identify"], 2)
        self.assertTrue(vip.feature_flags["ai_pricing"])
        self.assertFalse(vip.feature_flags["inventory_pallets"])

        # Assign VIP plan and verify live entitlements reflect plan values immediately
        sub = Subscription.objects.get(organization=self.saas_org)
        sub.plan = vip
        sub.save(update_fields=["plan"])
        self.assertTrue(has_feature(self.saas_org, "ai_pricing"))
        self.assertFalse(has_feature(self.saas_org, "inventory_pallets"))
        self.assertEqual(get_limit(self.saas_org, "max_active_products"), 300)
        self.assertEqual(get_action_credit_cost(self.saas_org, "intake_identify"), 2)

        # Edit plan flags & weights from UI
        edit_resp = self.client.post(
            reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": vip.pk}),
            {
                "name": "VIP Beta Plus",
                "name_es": "Beta VIP Plus",
                "description": "Updated desc.",
                "description_es": "Descripción actualizada.",
                "monthly_price_eur": "34.00",
                "stripe_price_id": "price_vip_456",
                "max_active_products": "350",
                "monthly_ai_credits": "600",
                "max_photos_per_product": "10",
                "max_seats": "4",
                "display_order": "12",
                "weight_intake_identify": "1",
                "weight_copywriting": "2",
                "weight_verify_compliance": "1",
                "weight_web_search_research": "4",
                "flag_ai_pricing": "1",
                "flag_inventory_pallets": "1",
            },
        )
        self.assertRedirects(edit_resp, reverse("inventory:platform_admin_plans"))
        self.assertTrue(has_feature(self.saas_org, "inventory_pallets"))
        self.assertFalse(has_feature(self.saas_org, "ai_web_search"))
        self.assertEqual(get_limit(self.saas_org, "max_active_products"), 350)
        self.assertEqual(get_action_credit_cost(self.saas_org, "copywriting"), 2)

        # Clone produces inactive private draft and redirects to edit view
        clone_resp = self.client.post(
            reverse("inventory:platform_admin_plan_clone", kwargs={"plan_id": vip.pk})
        )
        cloned = Plan.objects.get(code="vip-beta-copy")
        self.assertRedirects(clone_resp, reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": cloned.pk}))
        self.assertFalse(cloned.is_active)
        self.assertFalse(cloned.is_public)
        self.assertEqual(cloned.stripe_price_id, "")

        # Collision-safe second clone
        cloned2 = clone_plan(vip)
        self.assertEqual(cloned2.code, "vip-beta-copy-2")

    def test_disable_plan_force_migration_credits_and_default_promotion(self):
        basic = Plan.objects.get(code="basic")
        solo_pro = Plan.objects.get(code="solo-pro")
        shop_team = Plan.objects.get(code="shop-team")
        free_trial = Plan.objects.get(code="free-trial")
        set_plan_active(free_trial, active=False)
        set_plan_active(solo_pro, active=True)

        self.client.force_login(self.superadmin)

        # Unsubscribed plan disables cleanly without target_plan_id
        set_plan_active(shop_team, active=True)
        resp_empty_disable = self.client.post(
            reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": shop_team.pk}),
            {"action": "disable"},
        )
        self.assertRedirects(resp_empty_disable, reverse("inventory:platform_admin_plans"))
        shop_team.refresh_from_db()
        self.assertFalse(shop_team.is_active)

        # Attempting to disable basic (1 subscriber) without target_plan fails safely
        resp_missing_target = self.client.post(
            reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": basic.pk}),
            {"action": "disable"},
        )
        self.assertRedirects(resp_missing_target, reverse("inventory:platform_admin_plans"))
        basic.refresh_from_db()
        self.assertTrue(basic.is_active)

        # Invalid/inactive/unlimited/self migration targets also blocked
        unlimited = Plan.objects.get(code="unlimited")
        for bad_target in (basic.pk, shop_team.pk, unlimited.pk):
            self.client.post(
                reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": basic.pk}),
                {"action": "disable", "target_plan_id": str(bad_target)},
            )
            basic.refresh_from_db()
            self.assertTrue(basic.is_active)

        # Valid target without sync_credits preserves current credit balance and promotes default
        sub = Subscription.objects.get(organization=self.saas_org)
        sub.status = SubscriptionStatus.ACTIVE
        sub.ai_credits_balance = 77
        sub.save(update_fields=["status", "ai_credits_balance"])

        ok_resp = self.client.post(
            reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": basic.pk}),
            {"action": "disable", "target_plan_id": str(solo_pro.pk)},
        )
        self.assertRedirects(ok_resp, reverse("inventory:platform_admin_plans"))
        basic.refresh_from_db()
        solo_pro.refresh_from_db()
        sub.refresh_from_db()

        self.assertFalse(basic.is_active)
        self.assertFalse(basic.is_public)
        self.assertFalse(basic.is_default)
        self.assertTrue(solo_pro.is_default)
        self.assertEqual(sub.plan_id, solo_pro.pk)
        self.assertEqual(sub.ai_credits_balance, 77)
        self.assertTrue(has_feature(self.saas_org, "ai_pricing"))

        # Guardrail: solo_pro is now last active non-unlimited plan -> cannot be disabled
        with self.assertRaises(PlanValidationError):
            set_plan_active(solo_pro, active=False, target_plan=basic)

        # Re-enable basic and test force-migration WITH sync_credits=1
        set_plan_active(basic, active=True)
        resp_sync = self.client.post(
            reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": solo_pro.pk}),
            {"action": "disable", "target_plan_id": str(basic.pk), "sync_credits": "1"},
        )
        self.assertRedirects(resp_sync, reverse("inventory:platform_admin_plans"))
        sub.refresh_from_db()
        basic.refresh_from_db()
        self.assertEqual(sub.plan_id, basic.pk)
        self.assertEqual(sub.ai_credits_balance, 100)
        self.assertTrue(basic.is_default)
        self.assertTrue(
            AICreditLedger.objects.filter(
                organization=self.saas_org,
                action_key="plan_migration_sync",
                delta=23,
                balance_after=100,
            ).exists()
        )

    def test_plan_guardrails_for_unlimited_and_visibility(self):
        unlimited = Plan.objects.get(code="unlimited")
        solo_pro = Plan.objects.get(code="solo-pro")

        with self.assertRaises(PlanValidationError):
            set_plan_active(unlimited, active=False)
        with self.assertRaises(PlanValidationError):
            set_plan_public(unlimited, public=True)
        with self.assertRaises(PlanValidationError):
            set_default_plan(unlimited)
        with self.assertRaises(PlanValidationError):
            set_plan_public(solo_pro, public=True)
        with self.assertRaises(PlanValidationError):
            set_default_plan(solo_pro)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GTM_CONTAINER_ID="",
    )
    def test_dynamic_saas_landing_reflects_live_public_plans_and_localization(self):
        # Launch default shows Essential (solo-pro & shop-team hidden)
        resp_en = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(resp_en.status_code, 200)
        self.assertContains(resp_en, "Essential")
        self.assertNotContains(resp_en, "Solo Pro")
        self.assertNotContains(resp_en, "Shop &amp; Team")

        # Edit basic copy & caps -> reflected immediately on ES landing
        basic_plan = Plan.objects.get(code="basic")
        basic_plan.name_es = "Plan Inicial Rápido"
        basic_plan.description_es = "Empieza con catálogo real."
        basic_plan.max_active_products = 60
        basic_plan.monthly_ai_credits = 140
        basic_plan.save()

        resp_es = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(resp_es.status_code, 200)
        self.assertContains(resp_es, "Plan Inicial Rápido")
        self.assertContains(resp_es, "Empieza con catálogo real.")
        self.assertContains(resp_es, "60")
        self.assertContains(resp_es, "~70")
        self.assertContains(resp_es, "Hasta ~70 anuncios con IA / mes")
        self.assertNotContains(resp_es, "140 créditos")

        # Enabling solo-pro privately keeps it off `/` while making it assignable in `/platform-admin/`
        solo_pro = Plan.objects.get(code="solo-pro")
        set_plan_active(solo_pro, active=True)
        resp_private = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertNotContains(resp_private, "Solo Pro")

        self.client.force_login(self.superadmin)
        org_detail = self.client.get(
            reverse("inventory:platform_admin_org_detail", kwargs={"org_id": self.saas_org.pk})
        )
        self.assertContains(org_detail, "Solo Pro")

        # Publishing solo-pro reveals it on `/`
        set_plan_public(solo_pro, public=True)
        self.client.logout()
        resp_public = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp_public, "Solo Pro")

    def test_non_default_disable_zero_sub_default_promotion_and_downward_multi_tenant_sync(self):
        basic = Plan.objects.get(code="basic")
        solo_pro = Plan.objects.get(code="solo-pro")
        shop_team = Plan.objects.get(code="shop-team")
        set_plan_active(solo_pro, active=True)
        set_plan_active(shop_team, active=True)

        # Attach 2 tenants onto shop-team with high credit balances (testing downward delta < 0 + bulk sync)
        org_two = Organization.objects.create(name="Gamma Shop", slug="gamma-shop")
        sub1 = Subscription.objects.get(organization=self.saas_org)
        sub1.plan = shop_team
        sub1.ai_credits_balance = 500
        sub1.save(update_fields=["plan", "ai_credits_balance"])

        sub2 = get_or_create_subscription(org_two)
        sub2.plan = shop_team
        sub2.ai_credits_balance = 800
        sub2.save(update_fields=["plan", "ai_credits_balance"])

        # Disabling non-default subscribed plan (shop-team -> solo-pro) preserves basic as is_default=True
        res_non_default = set_plan_active(
            shop_team,
            active=False,
            target_plan=solo_pro,
            sync_credits=True,
            acting_user=self.superadmin,
        )
        basic.refresh_from_db()
        solo_pro.refresh_from_db()
        sub1.refresh_from_db()
        sub2.refresh_from_db()

        self.assertEqual(res_non_default["migrated_count"], 2)
        self.assertIsNone(res_non_default["new_default_plan"])
        self.assertTrue(basic.is_default)
        self.assertFalse(solo_pro.is_default)
        self.assertEqual(sub1.plan_id, solo_pro.pk)
        self.assertEqual(sub2.plan_id, solo_pro.pk)
        self.assertEqual(sub1.ai_credits_balance, 500)
        self.assertEqual(sub2.ai_credits_balance, 500)
        self.assertTrue(
            AICreditLedger.objects.filter(
                organization=org_two,
                action_key="plan_migration_sync",
                delta=-300,
                balance_after=500,
            ).exists()
        )

        # Disabling current is_default=True plan (basic) with 0 subscribers auto-promotes solo-pro
        self.assertEqual(basic.subscriptions.count(), 0)
        res_zero_sub_default = set_plan_active(basic, active=False)
        basic.refresh_from_db()
        solo_pro.refresh_from_db()
        self.assertEqual(res_zero_sub_default["migrated_count"], 0)
        self.assertEqual(res_zero_sub_default["new_default_plan"].pk, solo_pro.pk)
        self.assertFalse(basic.is_active)
        self.assertFalse(basic.is_default)
        self.assertTrue(solo_pro.is_default)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        GTM_CONTAINER_ID="",
    )
    def test_bounds_validation_view_error_paths_and_zero_quota_rendering(self):
        # NaN price, price overflow, and PostgreSQL int32 overflow rejected with PlanValidationError
        with self.assertRaises(PlanValidationError):
            create_plan(code="nan-plan", name="NaN Plan", monthly_price_eur="NaN")
        with self.assertRaises(PlanValidationError):
            create_plan(code="big-price", name="Big Price", monthly_price_eur="1000000.00")
        with self.assertRaises(PlanValidationError):
            create_plan(code="big-cap", name="Big Cap", max_active_products=2_147_483_648)

        # Non-unlimited plan with max_active_products=0 must display '0', NOT '∞', in plans_list
        zero_plan = create_plan(
            code="zero-sandbox",
            name="Zero Sandbox",
            max_active_products=0,
            monthly_ai_credits=0,
            is_active=True,
            is_public=False,
        )
        self.client.force_login(self.superadmin)
        list_resp = self.client.get(reverse("inventory:platform_admin_plans"))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, "Zero Sandbox")
        zero_card = [c for c in list_resp.context["plan_cards"] if c["plan"].pk == zero_plan.pk][0]
        self.assertEqual(zero_card["plan"].max_active_products, 0)
        # Only `unlimited` renders ∞ for Products (assert exact single card has is_unlimited=True)
        self.assertEqual(sum(1 for c in list_resp.context["plan_cards"] if c["plan"].is_unlimited), 1)

        # Edit view invalid POST preserves user input instead of wiping form
        bad_edit = self.client.post(
            reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": zero_plan.pk}),
            {
                "name": "Preserved Name",
                "monthly_price_eur": "Infinity",
                "max_active_products": "10",
                "monthly_ai_credits": "10",
                "max_photos_per_product": "5",
                "max_seats": "1",
                "display_order": "20",
            },
        )
        self.assertEqual(bad_edit.status_code, 200)
        self.assertContains(bad_edit, "Preserved Name")

        # Toggle endpoints handle invalid action / non-numeric target_plan_id cleanly, and toggle-public / set-default work
        self.assertRedirects(
            self.client.post(
                reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": zero_plan.pk}),
                {"action": "bogus"},
            ),
            reverse("inventory:platform_admin_plans"),
        )
        self.assertRedirects(
            self.client.post(
                reverse("inventory:platform_admin_plan_toggle_active", kwargs={"plan_id": zero_plan.pk}),
                {"action": "disable", "target_plan_id": "abc"},
            ),
            reverse("inventory:platform_admin_plans"),
        )
        self.assertRedirects(
            self.client.post(
                reverse("inventory:platform_admin_plan_toggle_public", kwargs={"plan_id": zero_plan.pk}),
                {"action": "publish"},
            ),
            reverse("inventory:platform_admin_plans"),
        )
        self.assertRedirects(
            self.client.post(
                reverse("inventory:platform_admin_plan_set_default", kwargs={"plan_id": zero_plan.pk}),
                {},
            ),
            reverse("inventory:platform_admin_plans"),
        )

        # Default plan with 0 products & 0 credits renders "0", NOT "50" / "100", on landing page
        basic = Plan.objects.get(code="basic")
        set_plan_public(basic, public=False)
        set_plan_public(zero_plan, public=False)
        self.client.logout()

        landing_zero = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(landing_zero.status_code, 200)
        self.assertEqual(landing_zero.context["default_plan"].name, "Zero Sandbox")
        self.assertEqual(landing_zero.context["default_plan"].max_active_products, 0)
        self.assertEqual(landing_zero.context["default_plan"].estimated_monthly_ai_listings, 0)
        self.assertNotContains(landing_zero, "One clear plan for professional resale")
        self.assertNotContains(landing_zero, 'id="planes"')
