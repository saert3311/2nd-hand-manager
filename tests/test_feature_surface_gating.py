import re
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from inventory.models import (
    Category,
    ClarificationCategory,
    ClarificationStatus,
    ComplianceStage,
    ComplianceVerdict,
    Organization,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Pallet,
    Plan,
    Product,
    ProductCondition,
    ProductStatus,
    Provider,
    ProviderType,
    get_default_organization,
)
from inventory.services.entitlements_service import get_or_create_subscription

User = get_user_model()


def _webp_upload(name: str = "item.webp") -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (64, 64), (10, 120, 140)).save(buf, format="WEBP")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/webp")


class Phase60LFeatureSurfaceGatingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_default = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="l60_superadmin",
            email="l60super@example.com",
            password="pw",
        )

        # Free Trial org (pallets=False, team=False, storefront=False)
        cls.solo_org = Organization.objects.create(name="Solo Workspace", slug="solo-workspace")
        cls.solo_owner = User.objects.create_user(
            username="solo60l@example.com",
            email="solo60l@example.com",
            password="pw",
            is_staff=True,
        )
        cls.solo_org.owner = cls.solo_owner
        cls.solo_org.save(update_fields=["owner"])
        OrganizationMembership.objects.create(
            organization=cls.solo_org,
            user=cls.solo_owner,
            role=OrganizationRole.OWNER,
        )
        cls.solo_sub = get_or_create_subscription(cls.solo_org)

        cls.category_electronics, _ = Category.objects.get_or_create(
            slug="electronics",
            defaults={"name": "Electronics"},
        )
        cls.solo_provider = Provider.objects.create(
            organization=cls.solo_org,
            name="Local Supplier L60",
            provider_type=ProviderType.WHOLESALER,
        )
        cls.solo_pallet = Pallet.objects.create(
            organization=cls.solo_org,
            number=77,
            provider=cls.solo_provider,
            purchase_price=Decimal("200.00"),
        )
        cls.solo_product = Product.objects.create(
            organization=cls.solo_org,
            created_by=cls.solo_owner,
            pallet=cls.solo_pallet,
            provider=cls.solo_provider,
            acquisition_cost=Decimal("34.50"),
            category=cls.category_electronics,
            condition=ProductCondition.VERY_GOOD,
            is_public=True,
            is_featured=True,
            is_reserved=False,
            ai_title="Canon PowerShot G7X",
            ai_description="Compact camera in great shape.",
            sale_price=Decimal("320.00"),
            status=ProductStatus.READY,
            compliance_status=ComplianceVerdict.APPROVED,
            compliance_risk_score=10,
            compliance_stage=ComplianceStage.STAGE_1_LEXICAL,
            compliance_report={
                "verdict": ComplianceVerdict.APPROVED,
                "risk_score": 10,
                "stage": ComplianceStage.STAGE_1_LEXICAL,
                "telemetry": {
                    "tokens_used": 420,
                    "naive_baseline_tokens": 12000,
                    "tokens_saved_percent": 96.5,
                },
                "platform_matrix": {},
            },
        )

    def test_intake_and_dashboard_hide_origin_and_pallet_provider_filters_until_team_upgrade(self):
        self.client.force_login(self.solo_owner)

        # 1. Free Trial hides id_origin and ignores stale/forged origin POST without hidden erroring
        intake_get = self.client.get(reverse("inventory:intake"))
        self.assertEqual(intake_get.status_code, 200)
        self.assertNotContains(intake_get, 'id="id_origin"')

        forged_post = self.client.post(
            reverse("inventory:intake"),
            {
                "origin": f"pallet:{self.solo_pallet.pk}",
                "pallet": str(self.solo_pallet.pk),
                "raw_note": "Forged or stale origin after downgrade",
                "sale_price": "45.00",
                "images": [_webp_upload()],
            },
            follow=True,
        )
        self.assertEqual(forged_post.status_code, 200)
        self.assertEqual(Product.objects.for_organization(self.solo_org).count(), 2)
        created = Product.objects.for_organization(self.solo_org).order_by("-id").first()
        self.assertEqual(created.raw_note, "Forged or stale origin after downgrade")
        self.assertIsNone(created.pallet)
        self.assertIsNone(created.provider)
        self.assertNotIn("last_intake_origin", self.client.session)

        # 2. Free Trial dashboard hides pallet/provider filters, card badges, and strips stale URL params
        dash_get = self.client.get(reverse("inventory:dashboard"), {"pallet": "none", "provider": "none"})
        self.assertEqual(dash_get.status_code, 200)
        self.assertNotContains(dash_get, 'id="palletFilterForm"')
        self.assertNotContains(dash_get, 'id="providerFilterForm"')
        self.assertNotContains(dash_get, "product-card-pallet-badge")
        self.assertNotContains(dash_get, "product-card-provider-badge")
        self.assertNotIn("pallet=", dash_get.context["query_string"])
        self.assertNotIn("provider=", dash_get.context["per_page_base_query"])
        self.assertEqual(dash_get.context["total_count"], 2)

        # 3. Upgrade to Shop & Team -> sticky origin session works; then downgrade keeps session ignored cleanly
        shop_team = Plan.objects.get(code="shop-team")
        shop_team.is_active = True
        shop_team.save(update_fields=["is_active"])
        self.solo_sub.plan = shop_team
        self.solo_sub.save(update_fields=["plan"])

        team_intake = self.client.get(reverse("inventory:intake"))
        self.assertContains(team_intake, 'id="id_origin"')
        self.client.post(
            reverse("inventory:intake"),
            {
                "origin": f"pallet:{self.solo_pallet.pk}",
                "raw_note": "Team item with pallet",
                "sale_price": "55.00",
                "images": [_webp_upload()],
            },
            follow=True,
        )
        self.assertEqual(self.client.session.get("last_intake_origin"), f"pallet:{self.solo_pallet.pk}")

        team_dash = self.client.get(reverse("inventory:dashboard"))
        self.assertContains(team_dash, 'id="palletFilterForm"')
        self.assertContains(team_dash, 'id="providerFilterForm"')
        self.assertContains(team_dash, "product-card-pallet-badge")

        # Downgrade back to free-trial while stale last_intake_origin remains in session
        free_trial = Plan.objects.get(code="free-trial")
        self.solo_sub.plan = free_trial
        self.solo_sub.save(update_fields=["plan"])
        downgraded_intake = self.client.get(reverse("inventory:intake"))
        self.assertNotContains(downgraded_intake, 'id="id_origin"')
        self.client.post(
            reverse("inventory:intake"),
            {"raw_note": "After downgrade save", "sale_price": "30.00", "images": [_webp_upload()]},
            follow=True,
        )
        latest = Product.objects.for_organization(self.solo_org).order_by("-id").first()
        self.assertEqual(latest.raw_note, "After downgrade save")
        self.assertIsNone(latest.pallet)
        self.assertIsNone(latest.provider)

    def test_detail_hides_origin_cost_storefront_doubt_and_preserves_hidden_data(self):
        self.client.force_login(self.solo_owner)
        detail_url = reverse("inventory:product_detail", kwargs={"pk": self.solo_product.pk})

        # 1. Free Trial GET checks: origin badges/fields, storefront category/visibility/featured/clicks, ask doubt, tokens hidden
        resp = self.client.get(detail_url)
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'id="product-pallet-badge"')
        self.assertNotContains(resp, 'id="product-provider-badge"')
        self.assertNotContains(resp, 'name="pallet"')
        self.assertNotContains(resp, 'name="provider"')
        self.assertNotContains(resp, 'id="acquisitionCostFieldGroup"')

        # Storefront hidden, Reserved & Condition present & balanced (note panelDirectNote uses name="category")
        self.assertNotContains(resp, 'id="id_category"')
        self.assertNotContains(resp, 'name="is_public"')
        self.assertNotContains(resp, 'name="is_featured"')
        self.assertNotContains(resp, 'id="metric-views-count"')
        self.assertNotContains(resp, 'id="metric-whatsapp-clicks"')
        self.assertNotContains(resp, 'id="metric-platform-clicks"')
        self.assertContains(resp, 'id="reservedToggleCard"')
        self.assertContains(resp, 'name="is_reserved"')
        self.assertContains(resp, 'name="condition"')

        # Notes: Ask Assistant hidden, Direct Note visible
        self.assertNotContains(resp, 'id="tabBtnAskDoubt"')
        self.assertNotContains(resp, 'id="panelAskDoubt"')
        self.assertContains(resp, 'id="panelDirectNote"')

        # Compliance & audit log: hidden on Free Trial when both initial_policy_check & ai_policy_analyzer are False
        self.assertNotContains(resp, 'id="clauseGuardCard"')
        self.assertNotContains(resp, 'id="clauseGuardStageBadge"')
        self.assertNotContains(resp, 'id="clauseGuardTokenSavings"')

        # Enabling initial_policy_check reveals Stage badge without token wording for non-superuser owner
        OrganizationFeatureOverride.objects.update_or_create(
            organization=self.solo_org,
            defaults={"feature_flags_override": {"initial_policy_check": True}},
        )
        try:
            comp_resp = self.client.get(detail_url)
            self.assertContains(comp_resp, 'id="clauseGuardStageBadge"')
            self.assertNotContains(comp_resp, 'id="clauseGuardTokenSavings"')
            html = comp_resp.content.decode("utf-8")
            cg_start = html.index('id="clauseGuardCard"')
            cg_end = html.index('id="tab-compliance"') if 'id="tab-compliance"' in html and html.index('id="tab-compliance"') > cg_start else cg_start + 3500
            audit_idx = html.find("Lifecycle Audit Trail", cg_start)
            if audit_idx != -1:
                cg_end = audit_idx
            cg_visible_text = re.sub(r"<[^>]+>", " ", re.sub(r"<!--.*?-->", "", html[cg_start:cg_end], flags=re.S))
            self.assertNotIn("token", cg_visible_text.lower())
        finally:
            OrganizationFeatureOverride.objects.filter(organization=self.solo_org).delete()

        # 2. Saving on Free Trial toggles Reserved on->off while strictly preserving hidden pallet/provider/cost/category/public/featured
        post_reserve_on = self.client.post(
            detail_url,
            {
                "reserved_condition_controls_present": "1",
                "ai_title": "Canon PowerShot G7X Updated",
                "ai_description": "Compact camera updated cleanly.",
                "sale_price": "315.00",
                "status": ProductStatus.READY,
                "condition": ProductCondition.NEW_WITH_TAGS,
                "is_reserved": "on",
            },
        )
        self.assertRedirects(post_reserve_on, detail_url)
        self.solo_product.refresh_from_db()
        self.assertTrue(self.solo_product.is_reserved)
        self.assertEqual(self.solo_product.condition, ProductCondition.NEW_WITH_TAGS)
        self.assertEqual(self.solo_product.pallet_id, self.solo_pallet.pk)
        self.assertEqual(self.solo_product.provider_id, self.solo_provider.pk)
        self.assertEqual(self.solo_product.acquisition_cost, Decimal("34.50"))
        self.assertEqual(self.solo_product.category_id, self.category_electronics.pk)
        self.assertTrue(self.solo_product.is_public)
        self.assertTrue(self.solo_product.is_featured)

        # Uncheck Reserved while omitting hidden storefront/pallet fields
        post_reserve_off = self.client.post(
            detail_url,
            {
                "reserved_condition_controls_present": "1",
                "ai_title": "Canon PowerShot G7X Updated",
                "ai_description": "Compact camera updated cleanly.",
                "sale_price": "315.00",
                "status": ProductStatus.READY,
                "condition": ProductCondition.GOOD,
            },
        )
        self.assertRedirects(post_reserve_off, detail_url)
        self.solo_product.refresh_from_db()
        self.assertFalse(self.solo_product.is_reserved)
        self.assertEqual(self.solo_product.condition, ProductCondition.GOOD)
        self.assertTrue(self.solo_product.is_public)
        self.assertTrue(self.solo_product.is_featured)
        self.assertEqual(self.solo_product.pallet_id, self.solo_pallet.pk)

        # Forged storefront & pallet parameters when unentitled cannot wipe preserved hidden data
        tamper_post = self.client.post(
            detail_url,
            {
                "storefront_controls_present": "1",
                "reserved_condition_controls_present": "1",
                "is_public": "",
                "is_featured": "",
                "category": "",
                "pallet": "",
                "provider": "",
                "acquisition_cost": "0.00",
                "ai_title": "Canon PowerShot G7X Tamper Test",
                "ai_description": "Tamper test",
                "sale_price": "315.00",
                "status": ProductStatus.READY,
                "condition": ProductCondition.GOOD,
            },
        )
        self.assertRedirects(tamper_post, detail_url)
        self.solo_product.refresh_from_db()
        self.assertTrue(self.solo_product.is_public)
        self.assertTrue(self.solo_product.is_featured)
        self.assertEqual(self.solo_product.category_id, self.category_electronics.pk)
        self.assertEqual(self.solo_product.pallet_id, self.solo_pallet.pk)
        self.assertEqual(self.solo_product.provider_id, self.solo_provider.pk)
        self.assertEqual(self.solo_product.acquisition_cost, Decimal("34.50"))

        # Check Stage 1 Safe also masks "(0 Tokens)" and Storefront Preview link stays hidden when can_use_storefront=False even if IS_SAAS_MODE=False
        self.solo_product.compliance_stage = ComplianceStage.STAGE_1_SAFE
        self.solo_product.save(update_fields=["compliance_stage"])
        OrganizationFeatureOverride.objects.update_or_create(
            organization=self.solo_org,
            defaults={"feature_flags_override": {"initial_policy_check": True}},
        )
        try:
            with override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront"):
                safe_resp = self.client.get(detail_url)
                self.assertNotContains(safe_resp, self.solo_product.get_public_url())
                safe_html = safe_resp.content.decode("utf-8")
                s_start = safe_html.index('id="clauseGuardCard"')
                s_end = safe_html.find("Lifecycle Audit Trail", s_start)
                if s_end == -1:
                    s_end = s_start + 3500
                safe_text = re.sub(r"<[^>]+>", " ", re.sub(r"<!--.*?-->", "", safe_html[s_start:s_end], flags=re.S))
                self.assertNotIn("token", safe_text.lower())
        finally:
            OrganizationFeatureOverride.objects.filter(organization=self.solo_org).delete()

        # 3. Backend gating on Ask Assistant Doubt vs Direct Note + Assistant role verification
        first_cat = ClarificationCategory.choices[0][0]
        doubt_url = reverse("inventory:add_clarification", kwargs={"pk": self.solo_product.pk})
        blocked_doubt = self.client.post(doubt_url, {"category": first_cat, "question": "Check lens?"})
        self.assertEqual(blocked_doubt.status_code, 403)
        self.assertEqual(self.solo_product.clarifications.filter(status=ClarificationStatus.PENDING).count(), 0)

        direct_url = reverse("inventory:add_direct_clarification", kwargs={"pk": self.solo_product.pk})
        ok_direct = self.client.post(direct_url, {"category": first_cat, "note": "Includes charger"}, follow=True)
        self.assertEqual(ok_direct.status_code, 200)
        self.assertTrue(self.solo_product.clarifications.filter(is_direct_note=True).exists())

        # Assistant role (`is_staff=False`) can add direct note & answer doubts when present, and gets rejected on manager ask-doubt
        asst_grp, _ = Group.objects.get_or_create(name="assistants")
        assistant = User.objects.create_user(
            username="asst60l@example.com",
            email="asst60l@example.com",
            password="pw",
            is_staff=False,
        )
        assistant.groups.add(asst_grp)
        OrganizationMembership.objects.create(
            organization=self.solo_org,
            user=assistant,
            role=OrganizationRole.ASSISTANT,
        )
        self.client.force_login(assistant)
        asst_direct = self.client.post(direct_url, {"category": first_cat, "note": "Verified cable"}, follow=True)
        self.assertEqual(asst_direct.status_code, 200)
        self.assertEqual(self.solo_product.clarifications.filter(is_direct_note=True).count(), 2)
        asst_doubt = self.client.post(doubt_url, {"category": first_cat, "question": "Not manager"})
        self.assertIn(asst_doubt.status_code, (302, 403))

    @override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront")
    def test_storefront_controls_and_superuser_token_visibility(self):
        # Enable storefront + team + pallets via OrganizationFeatureOverride
        OrganizationFeatureOverride.objects.update_or_create(
            organization=self.solo_org,
            defaults={
                "feature_flags_override": {
                    "inventory_pallets": True,
                    "team_assistants": True,
                    "public_storefront": True,
                    "ai_policy_analyzer": True,
                }
            },
        )
        detail_url = reverse("inventory:product_detail", kwargs={"pk": self.solo_product.pk})

        # Regular owner/manager sees team, pallets, storefront controls — STILL never sees token economics
        self.client.force_login(self.solo_owner)
        owner_resp = self.client.get(detail_url)
        self.assertContains(owner_resp, 'id="product-pallet-badge"')
        self.assertContains(owner_resp, 'id="acquisitionCostFieldGroup"')
        self.assertContains(owner_resp, 'name="category"')
        self.assertContains(owner_resp, 'name="is_public"')
        self.assertContains(owner_resp, 'id="metric-views-count"')
        self.assertContains(owner_resp, 'id="tabBtnAskDoubt"')
        self.assertNotContains(owner_resp, 'id="clauseGuardTokenSavings"')

        # verify_compliance toast omits token percentage for non-superuser
        mock_compliance = {
            "verdict": ComplianceVerdict.APPROVED,
            "risk_score": 8,
            "stage": ComplianceStage.STAGE_2_TARGETED,
            "matched_clauses": [],
            "sanitized_actions": [],
            "summary": "Safe.",
            "platform_matrix": {},
            "telemetry": {"tokens_used": 310, "naive_baseline_tokens": 12000, "tokens_saved_percent": 97.4},
        }
        with patch("inventory.views.verify_product_compliance_ai", return_value=mock_compliance):
            verify_url = reverse("inventory:product_verify_compliance", kwargs={"pk": self.solo_product.pk})
            owner_verify = self.client.post(verify_url, follow=True)
            self.assertEqual(owner_verify.status_code, 200)
            self.assertNotContains(owner_verify, "tokens saved")

        # Superuser sees #clauseGuardTokenSavings AND tokens saved toast
        OrganizationMembership.objects.get_or_create(
            organization=self.solo_org,
            user=self.superadmin,
            defaults={"role": OrganizationRole.MANAGER},
        )
        self.client.force_login(self.superadmin)
        super_resp = self.client.get(detail_url)
        self.assertEqual(super_resp.status_code, 200)
        self.assertContains(super_resp, 'id="clauseGuardTokenSavings"')
        with patch("inventory.views.verify_product_compliance_ai", return_value=mock_compliance):
            super_verify = self.client.post(verify_url, follow=True)
            self.assertEqual(super_verify.status_code, 200)
            self.assertContains(super_verify, "tokens saved")
