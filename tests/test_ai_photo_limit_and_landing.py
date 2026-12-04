from io import BytesIO
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from inventory.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    Product,
    ProductImage,
    get_default_organization,
)
from inventory.services.ai_service import (
    PREFLIGHT_EN_INSTRUCTION,
    PREFLIGHT_ES_INSTRUCTION,
    generate_product_listing,
)
from inventory.services.entitlements_service import (
    get_entitlement_snapshot,
    get_limit,
    get_or_create_subscription,
    has_feature,
)
from inventory.services.plan_service import PlanValidationError, clone_plan, create_plan, update_plan

User = get_user_model()


def _make_webp_bytes(color=(30, 144, 255)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="WEBP")
    return buf.getvalue()


class Phase60KAIPhotoLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_default = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="k60_superadmin",
            email="k60super@example.com",
            password="pw",
        )
        cls.tenant_org = Organization.objects.create(name="PhotoCap Shop", slug="photocap-shop")
        cls.tenant_owner = User.objects.create_user(
            username="photocap@example.com",
            email="photocap@example.com",
            password="pw",
            is_staff=True,
        )
        cls.tenant_org.owner = cls.tenant_owner
        cls.tenant_org.save(update_fields=["owner"])
        OrganizationMembership.objects.create(
            organization=cls.tenant_org,
            user=cls.tenant_owner,
            role=OrganizationRole.OWNER,
        )
        get_or_create_subscription(cls.tenant_org)

    def test_seeded_ai_photo_defaults_and_plan_validation_bounds(self):
        free_trial = Plan.objects.get(code="free-trial")
        self.assertEqual(free_trial.max_ai_photos_per_product, 3)
        self.assertEqual(get_limit(self.tenant_org, "max_ai_photos_per_product"), 3)
        self.assertEqual(get_entitlement_snapshot(self.tenant_org)["max_ai_photos_per_product"], 3)

        with self.assertRaises(PlanValidationError):
            create_plan(
                code="invalid-zero-ai",
                name="Zero AI",
                max_ai_photos_per_product=0,
            )
        with self.assertRaises(PlanValidationError):
            create_plan(
                code="invalid-high-ai",
                name="High AI",
                max_ai_photos_per_product=21,
            )

        custom_plan = create_plan(
            code="studio-ai-6",
            name="Studio AI 6",
            max_photos_per_product=12,
            max_ai_photos_per_product=6,
            is_active=True,
        )
        self.assertEqual(custom_plan.max_ai_photos_per_product, 6)

        update_plan(
            custom_plan,
            name="Studio AI 8",
            max_photos_per_product=12,
            max_ai_photos_per_product=8,
        )
        custom_plan.refresh_from_db()
        self.assertEqual(custom_plan.max_ai_photos_per_product, 8)

        cloned = clone_plan(custom_plan)
        self.assertEqual(cloned.max_ai_photos_per_product, 8)

    def test_platform_admin_plan_and_org_override_views_manage_ai_photo_limit(self):
        self.client.force_login(self.superadmin)
        free_trial = Plan.objects.get(code="free-trial")

        edit_url = reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": free_trial.pk})
        get_resp = self.client.get(edit_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'name="max_ai_photos_per_product"')

        post_resp = self.client.post(
            edit_url,
            {
                "name": free_trial.name,
                "name_es": free_trial.name_es,
                "description": free_trial.description,
                "description_es": free_trial.description_es,
                "monthly_price_eur": "0.00",
                "stripe_price_id": "",
                "max_active_products": "50",
                "monthly_ai_credits": "100",
                "max_photos_per_product": "10",
                "max_ai_photos_per_product": "5",
                "max_seats": "1",
                "display_order": "10",
                "weight_intake_identify": "1",
                "weight_copywriting": "1",
                "weight_verify_compliance": "1",
                "weight_web_search_research": "2",
            },
            follow=True,
        )
        self.assertEqual(post_resp.status_code, 200)
        free_trial.refresh_from_db()
        self.assertEqual(free_trial.max_ai_photos_per_product, 5)
        self.assertContains(post_resp, "5")

        override_url = reverse("inventory:platform_admin_update_entitlements", kwargs={"org_id": self.tenant_org.pk})
        bad_override = self.client.post(
            override_url,
            {
                "subscription_status": "trialing",
                "max_ai_photos_per_product_override": "25",
            },
            follow=True,
        )
        self.assertEqual(bad_override.status_code, 200)
        self.assertEqual(get_limit(self.tenant_org, "max_ai_photos_per_product"), 5)

        # Reject "0" override atomically without persisting simultaneous subscription status/plan changes
        shop_team = Plan.objects.get(code="shop-team")
        shop_team.is_active = True
        shop_team.save(update_fields=["is_active"])
        zero_override = self.client.post(
            override_url,
            {
                "plan_id": str(shop_team.pk),
                "subscription_status": "active",
                "max_ai_photos_per_product_override": "0",
            },
            follow=True,
        )
        self.assertEqual(zero_override.status_code, 200)
        sub_after_zero = get_or_create_subscription(self.tenant_org)
        self.assertEqual(sub_after_zero.plan_id, free_trial.pk)
        self.assertEqual(sub_after_zero.status, "trialing")
        self.assertEqual(get_limit(self.tenant_org, "max_ai_photos_per_product"), 5)

        ok_override = self.client.post(
            override_url,
            {
                "subscription_status": "trialing",
                "max_ai_photos_per_product_override": "2",
            },
            follow=True,
        )
        self.assertEqual(ok_override.status_code, 200)
        self.assertEqual(get_limit(self.tenant_org, "max_ai_photos_per_product"), 2)

        # Clearing override reverts cleanly back to plan limit
        clear_override = self.client.post(
            override_url,
            {
                "subscription_status": "trialing",
                "max_ai_photos_per_product_override": "",
            },
            follow=True,
        )
        self.assertEqual(clear_override.status_code, 200)
        self.assertEqual(get_limit(self.tenant_org, "max_ai_photos_per_product"), 5)

        # HTTP validation rejects invalid plan max_ai_photos_per_product values ("0", "21", "abc")
        for bad_val in ("0", "21", "abc"):
            bad_edit = self.client.post(
                edit_url,
                {
                    "name": free_trial.name,
                    "monthly_price_eur": "0.00",
                    "max_active_products": "50",
                    "monthly_ai_credits": "100",
                    "max_photos_per_product": "10",
                    "max_ai_photos_per_product": bad_val,
                    "max_seats": "1",
                    "display_order": "10",
                },
            )
            self.assertEqual(bad_edit.status_code, 200)
            free_trial.refresh_from_db()
            self.assertEqual(free_trial.max_ai_photos_per_product, 5)

        create_url = reverse("inventory:platform_admin_plan_create")
        bad_create = self.client.post(
            create_url,
            {
                "code": "bad-ai-create",
                "name": "Bad AI Create",
                "monthly_price_eur": "0.00",
                "max_active_products": "50",
                "monthly_ai_credits": "100",
                "max_photos_per_product": "10",
                "max_ai_photos_per_product": "21",
                "max_seats": "1",
                "display_order": "10",
            },
        )
        self.assertEqual(bad_create.status_code, 200)
        self.assertFalse(Plan.objects.filter(code="bad-ai-create").exists())

    @override_settings(GEMINI_API_KEY="test-fake-key")
    @patch("inventory.services.ai_service.genai.Client")
    def test_uniform_ai_photo_limit_enforced_in_intake_and_listing_ai(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client

        identify_resp_obj = MagicMock()
        identify_resp_obj.text = (
            '{"identified_title": "Sony WH-1000XM4", "category": "Electronics", '
            '"detected_attributes": ["Black"], "missing_or_recommended_info": [], '
            '"suggested_note": "Clean headphones", "estimated_retail_price": 299.0, '
            '"estimated_resale_price": 150.0, "risk_level": "SAFE", '
            '"risk_reason": "", "compliance_issues": []}'
        )
        listing_resp_obj = MagicMock()
        listing_resp_obj.text = (
            '{"title": "Auriculares Sony WH-1000XM4", '
            '"description": "Auriculares en buen estado.", '
            '"category_slug": "other", "condition": "good", '
            '"estimated_retail_price": 299.0, "estimated_resale_price": 150.0, '
            '"risk_level": "SAFE", "risk_reason": "", "compliance_issues": []}'
        )

        # Prompt copy should no longer hardcode 3 photos
        self.assertNotIn("3 fotos", PREFLIGHT_ES_INSTRUCTION)
        self.assertNotIn("3 photos", PREFLIGHT_EN_INSTRUCTION)

        # Configure plan to 2 AI photos (while storage allows 10)
        plan = get_or_create_subscription(self.tenant_org).plan
        plan.max_ai_photos_per_product = 2
        plan.save(update_fields=["max_ai_photos_per_product"])

        self.client.force_login(self.tenant_owner)
        intake_page = self.client.get(reverse("inventory:intake"))
        self.assertEqual(intake_page.status_code, 200)
        self.assertContains(intake_page, "const maxAiPhotos = 2;")
        self.assertContains(intake_page, "files.slice(0, maxAiPhotos)")

        mock_client.models.generate_content.return_value = identify_resp_obj
        img_bytes = _make_webp_bytes()
        uploads = [
            SimpleUploadedFile(f"photo_{idx}.webp", img_bytes, content_type="image/webp")
            for idx in range(6)
        ]
        id_resp = self.client.post(
            reverse("inventory:intake_identify"),
            {"raw_note": "sony headphones", "images": uploads},
        )
        self.assertEqual(id_resp.status_code, 200)
        self.assertTrue(id_resp.json()["success"])
        sent_contents = mock_client.models.generate_content.call_args.kwargs["contents"]
        # Contents has N image Parts followed by 1 text prompt
        self.assertEqual(len(sent_contents) - 1, 2)

        # Create Product with 6 stored images and confirm generate_product_listing also caps to 2 -> then 6
        product = Product.objects.create(
            organization=self.tenant_org,
            created_by=self.tenant_owner,
            raw_note="Sony headphones with case",
        )
        for idx in range(6):
            ProductImage.objects.create(
                product=product,
                image=SimpleUploadedFile(f"p_{idx}.webp", img_bytes, content_type="image/webp"),
                order=idx,
            )

        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.return_value = listing_resp_obj
        generate_product_listing(product, language="es", organization=self.tenant_org)
        sent_listing_contents = mock_client.models.generate_content.call_args.kwargs["contents"]
        self.assertEqual(len(sent_listing_contents) - 1, 2)

        # Increase plan cap to 6 -> both HTTP POST /intake/identify/ and listing copywriting analyze all 6 photos
        plan.max_ai_photos_per_product = 6
        plan.save(update_fields=["max_ai_photos_per_product"])

        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.return_value = identify_resp_obj
        uploads_6 = [
            SimpleUploadedFile(f"p6_{idx}.webp", img_bytes, content_type="image/webp")
            for idx in range(7)
        ]
        http_id_6 = self.client.post(
            reverse("inventory:intake_identify"),
            {"raw_note": "sony", "images": uploads_6},
        )
        self.assertEqual(http_id_6.status_code, 200)
        self.assertTrue(http_id_6.json()["success"])
        self.assertEqual(len(mock_client.models.generate_content.call_args.kwargs["contents"]) - 1, 6)

        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.return_value = listing_resp_obj
        generate_product_listing(product, language="es", organization=self.tenant_org)
        self.assertEqual(len(mock_client.models.generate_content.call_args.kwargs["contents"]) - 1, 6)

        # Org override (= 1) supersedes plan cap (= 6) across /intake/, POST /intake/identify/, and generate_product_listing
        from inventory.models import OrganizationFeatureOverride

        OrganizationFeatureOverride.objects.update_or_create(
            organization=self.tenant_org,
            defaults={"max_ai_photos_per_product_override": 1},
        )
        intake_overridden = self.client.get(reverse("inventory:intake"))
        self.assertContains(intake_overridden, "const maxAiPhotos = 1;")

        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.return_value = identify_resp_obj
        uploads_ov = [
            SimpleUploadedFile(f"pov_{idx}.webp", img_bytes, content_type="image/webp")
            for idx in range(4)
        ]
        http_id_ov = self.client.post(
            reverse("inventory:intake_identify"),
            {"raw_note": "sony", "images": uploads_ov},
        )
        self.assertEqual(http_id_ov.status_code, 200)
        self.assertEqual(len(mock_client.models.generate_content.call_args.kwargs["contents"]) - 1, 1)

        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.return_value = listing_resp_obj
        generate_product_listing(product, language="es", organization=self.tenant_org)
        self.assertEqual(len(mock_client.models.generate_content.call_args.kwargs["contents"]) - 1, 1)


class Phase60KSaaSLandingCopyTests(TestCase):
    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, APP_MODE="saas")
    def test_landing_marketplaces_manual_copy_and_plan_cards_en_and_es(self):
        # 1. Seeded DB alignment: web search moved from solo-pro -> shop-team; lightweight free-trial copy
        free_trial = Plan.objects.get(code="free-trial")
        solo_pro = Plan.objects.get(code="solo-pro")
        shop_team = Plan.objects.get(code="shop-team")

        self.assertIn("lightweight", free_trial.description.lower())
        self.assertNotIn("basic", free_trial.description.lower())
        self.assertIn("ligera y directa", free_trial.description_es.lower())
        self.assertNotIn("básico", free_trial.description_es.lower())

        self.assertFalse((solo_pro.feature_flags or {}).get("ai_web_search"))
        self.assertTrue((shop_team.feature_flags or {}).get("ai_web_search"))

        pro_org = Organization.objects.create(name="Pro Check Org", slug="pro-check-org")
        sub = get_or_create_subscription(pro_org)
        sub.plan = solo_pro
        sub.save(update_fields=["plan"])
        self.assertFalse(has_feature(pro_org, "ai_web_search"))

        # 2. Landing EN checks: no Wallapop/Vinted, ready to copy & paste in your favorite Marketplace (no 'manual'/'by hand' framing),
        #    Pro vs Business cards, Free Trial checks, FAQ #1 non-bot transparency
        resp_en = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(resp_en.status_code, 200)
        html_en = resp_en.content.decode("utf-8")
        self.assertNotIn("wallapop", html_en.lower())
        self.assertNotIn("vinted", html_en.lower())
        self.assertNotIn("copy and paste manually", html_en.lower())
        self.assertNotIn("manual 1-tap copy", html_en.lower())
        self.assertNotIn("manual paste", html_en.lower())
        self.assertNotIn("by hand", html_en.lower())
        self.assertNotIn("1-tap", html_en.lower())
        self.assertNotIn("one tap", html_en.lower())
        self.assertIn("Marketplaces", html_en)
        self.assertIn("sell on Marketplaces without bots or account blocks", html_en)
        self.assertIn("Ready to copy &amp; paste in your favorite Marketplace", html_en)
        self.assertIn("so you simply copy and paste into your favorite Marketplace", html_en)
        self.assertIn("AI photo identification &amp; structured listing copy", html_en)
        self.assertIn("Mobile photos compressed &amp; ready to upload", html_en)
        self.assertNotIn("webp", html_en.lower())
        self.assertIn("tailored marketplace copy, and policy checks", html_en)

        # Ensure Web Research & Web Push are disabled (Not included) on Pro card and enabled (Included) on Business card
        pro_card_start = html_en.index("Pro Plan")
        business_card_start = html_en.index("Business Plan")
        pro_card_html = html_en[pro_card_start:business_card_start]
        business_card_html = html_en[business_card_start:]
        self.assertIn("Not included:", pro_card_html)
        self.assertIn("AI Web Research", pro_card_html)
        self.assertIn("Included:", business_card_html)
        self.assertIn("AI Web Research", business_card_html)

        # 3. Landing ES checks: Spanish positioning, zero Wallapop/Vinted, zero 'manual'/'a mano'/'un toque',
        #    Pro vs Business (Negocios) alignment
        resp_es = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(resp_es.status_code, 200)
        html_es = resp_es.content.decode("utf-8")
        self.assertNotIn("wallapop", html_es.lower())
        self.assertNotIn("vinted", html_es.lower())
        self.assertNotIn("un toque", html_es.lower())
        self.assertNotIn("1 toque", html_es.lower())
        self.assertIn("Fotos desde el móvil ligeras y listas para subir", html_es)
        self.assertNotIn("webp", html_es.lower())
        self.assertNotIn("pegado manual", html_es.lower())
        self.assertNotIn(" a mano", html_es.lower())
        self.assertNotIn("manualmente", html_es.lower())
        self.assertNotIn("100 % manual", html_es.lower())
        self.assertIn("Herramienta ligera y directa", html_es)
        self.assertIn("vende en Marketplaces sin bots ni bloqueos", html_es)
        self.assertIn("Listo para copiar y pegar en tu Marketplace favorito", html_es)
        self.assertIn("Plan Negocios", html_es)
        self.assertNotIn("Plan Equipo", html_es)
        self.assertIn("nunca conecta bots automáticos", html_es)
        self.assertIn("Identificación de fotos con IA y redacción estructurada de anuncios", html_es)
        self.assertIn("referencias de precio, textos por marketplace y control de políticas", html_es)

        # 4. Shared legal footer hides Wallapop tagline; /terms/ retains legal non-affiliation disclaimer
        privacy_es = self.client.get(reverse("saas_privacy"), HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(privacy_es.status_code, 200)
        self.assertNotIn("wallapop", privacy_es.content.decode("utf-8").lower())

        terms_es = self.client.get(reverse("saas_terms"), HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(terms_es.status_code, 200)
        self.assertContains(terms_es, "Wallapop S.L.")

        # 5. Multi-plan landing: publishing solo-pro renders feature_rows with free-trial ai_pricing=False and solo-pro ai_pricing=True
        solo_pro.is_active = True
        solo_pro.is_public = True
        solo_pro.save(update_fields=["is_active", "is_public"])
        multi_en = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(multi_en.status_code, 200)
        annotated = {p.code: {r["key"]: r["enabled"] for r in p.feature_rows} for p in multi_en.context["plans"]}
        self.assertFalse(annotated["free-trial"]["ai_pricing"])
        self.assertTrue(annotated["free-trial"]["starter_0"])
        self.assertTrue(annotated["solo-pro"]["ai_pricing"])
        self.assertFalse(annotated["solo-pro"]["ai_web_search"])
