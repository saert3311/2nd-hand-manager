import datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.sql import Query
from django.db.models.sql.compiler import SQLCompiler
from django.test import TestCase, override_settings
from django.urls import reverse

from inventory.models import (
    ClarificationCategory,
    ClarificationStatus,
    Organization,
    OrganizationApprovalStatus,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Pallet,
    Product,
    ProductClarification,
    ProductImage,
    ProductStatus,
    Provider,
    ProviderType,
    PushSubscription,
    get_default_organization,
)
from inventory.permissions import ROLE_MANAGER, is_manager, is_platform_admin
from inventory.services.intake_batch_service import record_product_intake
from inventory.services.push_service import send_push_to_group
from tests.helpers import make_test_image_bytes

User = get_user_model()


class TenantIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_default = get_default_organization()
        cls.org_a = Organization.objects.create(name="Alpha Vintage", slug="alpha-vintage")
        cls.org_b = Organization.objects.create(name="Beta Resale", slug="beta-resale")

        cls.owner_a = User.objects.create_user(username="owner_a", email="a@example.com", password="pw")
        cls.asst_a = User.objects.create_user(username="asst_a", email="aa@example.com", password="pw")
        cls.owner_b = User.objects.create_user(username="owner_b", email="b@example.com", password="pw")

        OrganizationMembership.objects.create(
            organization=cls.org_a, user=cls.owner_a, role=OrganizationRole.OWNER
        )
        OrganizationMembership.objects.create(
            organization=cls.org_a, user=cls.asst_a, role=OrganizationRole.ASSISTANT
        )
        OrganizationMembership.objects.create(
            organization=cls.org_b, user=cls.owner_b, role=OrganizationRole.OWNER
        )

        cls.provider_a = Provider.objects.create(
            organization=cls.org_a, name="Local Supplier", provider_type=ProviderType.WHOLESALER
        )
        cls.pallet_a = Pallet.objects.create(
            organization=cls.org_a,
            number=1,
            received_date=datetime.date(2026, 11, 1),
            provider=cls.provider_a,
        )
        cls.product_a = Product.objects.create(
            organization=cls.org_a,
            pallet=cls.pallet_a,
            raw_note="Alpha Sony Discman",
            ai_title="Sony Discman D-121",
            ai_description="Classic portable CD player",
            sale_price="45.00",
            is_public=True,
            created_by=cls.asst_a,
        )
        cls.image_a = ProductImage.objects.create(
            product=cls.product_a,
            image=SimpleUploadedFile("a.webp", make_test_image_bytes(), content_type="image/webp"),
            order=0,
        )
        cls.clarification_a = ProductClarification.objects.create(
            product=cls.product_a,
            category=ClarificationCategory.GENERAL,
            question="Does battery door latch cleanly?",
            status=ClarificationStatus.PENDING,
            asked_by=cls.owner_a,
        )

        cls.product_b = Product.objects.create(
            organization=cls.org_b,
            raw_note="Beta Nike Windbreaker",
            ai_title="Nike 90s Windbreaker",
            ai_description="Mint condition",
            sale_price="35.00",
            is_public=True,
            created_by=cls.owner_b,
        )

    def test_cross_tenant_product_and_subresource_endpoints_return_404(self):
        self.client.force_login(self.owner_b)

        get_urls = [
            reverse("inventory:product_detail", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:download_zip", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:pallet_edit", kwargs={"pk": self.pallet_a.pk}),
            reverse("inventory:provider_edit", kwargs={"pk": self.provider_a.pk}),
        ]
        for url in get_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 404, f"Expected 404 on GET {url}, got {resp.status_code}")

        post_urls = [
            reverse("inventory:product_soft_delete", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:product_restore", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:product_permanent_delete", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:generate_ai", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:product_verify_compliance", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:add_clarification", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:add_direct_clarification", kwargs={"pk": self.product_a.pk}),
            reverse(
                "inventory:answer_clarification",
                kwargs={"pk": self.product_a.pk, "clarification_pk": self.clarification_a.pk},
            ),
            reverse(
                "inventory:delete_clarification",
                kwargs={"pk": self.product_a.pk, "clarification_pk": self.clarification_a.pk},
            ),
            reverse("inventory:product_reorder_images", kwargs={"pk": self.product_a.pk}),
            reverse("inventory:product_upload_images", kwargs={"pk": self.product_a.pk}),
            reverse(
                "inventory:product_delete_image",
                kwargs={"pk": self.product_a.pk, "image_id": self.image_a.pk},
            ),
            reverse(
                "inventory:product_edit_image",
                kwargs={"pk": self.product_a.pk, "image_id": self.image_a.pk},
            ),
            reverse("inventory:pallet_delete", kwargs={"pk": self.pallet_a.pk}),
            reverse("inventory:provider_delete", kwargs={"pk": self.provider_a.pk}),
        ]
        for url in post_urls:
            resp = self.client.post(url, {})
            self.assertEqual(resp.status_code, 404, f"Expected 404 on POST {url}, got {resp.status_code}")

        self.product_a.refresh_from_db()
        self.assertFalse(self.product_a.is_deleted)

    def test_dashboard_search_counts_and_navbar_badge_are_tenant_scoped(self):
        self.client.force_login(self.owner_b)
        resp = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Nike 90s Windbreaker")
        self.assertNotContains(resp, "Sony Discman D-121")
        # Org A has a pending clarification, Org B has 0 -> Org B badge count must be 0
        self.assertEqual(resp.context["pending_clarifications_count"], 0)
        self.assertEqual(resp.context["total_count"], 1)

        # Global search for Org A keyword returns 0 results in Org B
        search_resp = self.client.get(reverse("inventory:dashboard"), {"q": "Discman"})
        self.assertEqual(search_resp.status_code, 200)
        self.assertEqual(search_resp.context["total_count"], 0)

    def test_empty_trash_only_purges_caller_organization(self):
        self.product_a.soft_delete(user=self.owner_a)
        self.client.force_login(self.owner_b)
        resp = self.client.post(reverse("inventory:dashboard_empty_trash"), {"mode": "all"})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Product.objects.filter(pk=self.product_a.pk).exists())

    def test_two_organizations_can_share_pallet_number_and_provider_name(self):
        provider_b = Provider.objects.create(
            organization=self.org_b, name="Local Supplier", provider_type=ProviderType.WHOLESALER
        )
        pallet_b = Pallet.objects.create(
            organization=self.org_b,
            number=1,
            received_date=datetime.date(2026, 11, 2),
            provider=provider_b,
        )
        self.assertEqual(pallet_b.number, self.pallet_a.number)
        self.assertEqual(provider_b.name, self.provider_a.name)
        self.assertNotEqual(provider_b.slug, "")

    def test_product_image_upload_path_is_tenant_prefixed(self):
        self.assertTrue(self.image_a.image.name.startswith(f"tenants/{self.org_a.pk}/products/"))

    @override_settings(VAPID_PUBLIC_KEY="pub", VAPID_PRIVATE_KEY="priv")
    @patch("inventory.services.push_service.webpush")
    def test_push_notifications_never_cross_organization_boundaries(self, mock_webpush):
        for org in (self.org_a, self.org_b):
            OrganizationFeatureOverride.objects.update_or_create(
                organization=org,
                defaults={"feature_flags_override": {"push_notifications": True}},
            )
        PushSubscription.objects.create(
            user=self.owner_a,
            endpoint="https://push.example.com/org-a",
            p256dh="k1",
            auth="a1",
        )
        PushSubscription.objects.create(
            user=self.owner_b,
            endpoint="https://push.example.com/org-b",
            p256dh="k2",
            auth="a2",
        )
        sent = send_push_to_group(
            group_name=ROLE_MANAGER,
            title="Test Alert",
            body="Org A only",
            organization=self.org_a,
        )
        self.assertEqual(sent, 1)
        self.assertEqual(mock_webpush.call_count, 1)
        endpoint_called = mock_webpush.call_args.kwargs["subscription_info"]["endpoint"]
        self.assertEqual(endpoint_called, "https://push.example.com/org-a")

    def test_intake_batch_session_is_tenant_scoped(self):
        session = record_product_intake(self.product_a, assistant=self.asst_a)
        self.assertIsNotNone(session)
        self.assertEqual(session.organization_id, self.org_a.pk)

    def test_saas_owner_is_workspace_manager_but_blocked_from_django_admin(self):
        self.assertTrue(is_manager(self.owner_a, organization=self.org_a))
        self.assertFalse(is_manager(self.owner_a, organization=self.org_b))
        self.assertFalse(is_platform_admin(self.owner_a))

        self.client.force_login(self.owner_a)
        resp = self.client.get("/admin/")
        self.assertEqual(resp.status_code, 403)

    def test_suspended_organization_blocks_workspace_access(self):
        self.org_b.approval_status = OrganizationApprovalStatus.SUSPENDED
        self.org_b.save(update_fields=["approval_status"])
        self.client.force_login(self.owner_b)
        resp = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(resp.status_code, 403)

    def test_public_visible_excludes_non_internal_saas_organizations(self):
        internal_prod = Product.objects.create(
            organization=self.org_default,
            raw_note="Store item",
            ai_title="Rápido Pack Store Item",
            ai_description="Available in Alfafar",
            sale_price="25.00",
            status=ProductStatus.READY,
            is_public=True,
        )
        visible_ids = set(Product.objects.public_visible().values_list("id", flat=True))
        self.assertIn(internal_prod.pk, visible_ids)
        self.assertNotIn(self.product_a.pk, visible_ids)
        self.assertNotIn(self.product_b.pk, visible_ids)

    def test_unaccent_icontains_generates_postgresql_translate_sql(self):
        from django.db import connection

        class DummyPgConn:
            vendor = "postgresql"
            ops = connection.ops
            features = connection.features

        qs = Product.objects.order_by().filter(ai_title__unaccent_icontains="Camara")
        compiler = SQLCompiler(qs.query if isinstance(qs.query, Query) else qs.query, DummyPgConn(), "default")
        sql, params = compiler.as_sql()
        self.assertIn("translate(LOWER(", sql)
        self.assertIn("ESCAPE '\\'", sql)
        self.assertTrue(any("camara" in str(p).lower() for p in params))

    def test_legacy_group_manager_does_not_have_manager_rights_on_non_internal_saas_org(self):
        from django.contrib.auth.models import Group

        legacy_mgr = User.objects.create_user(
            username="legacy_mgr", email="lmgr@example.com", password="pw", is_staff=False
        )
        mgr_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        legacy_mgr.groups.add(mgr_group)

        self.assertTrue(is_manager(legacy_mgr, organization=self.org_default))
        self.assertFalse(is_manager(legacy_mgr, organization=self.org_a))
