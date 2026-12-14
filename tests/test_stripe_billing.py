import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import stripe
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core import mail
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from inventory.models import (
    AICreditLedger,
    BillingProvider,
    Organization,
    OrganizationApprovalStatus,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    StripeWebhookEvent,
    StripeWebhookStatus,
    Subscription,
    SubscriptionStatus,
    TrialRedemption,
)
from inventory.services.entitlements_service import (
    InsufficientCreditsError,
    consume_credits,
    get_or_create_subscription,
    has_feature,
)
from inventory.services.plan_service import PlanValidationError, migrate_plan_workspaces, set_plan_active
from inventory.services.stripe_service import (
    canonicalize_email,
    create_checkout_session,
    hash_trial_email,
    is_trial_eligible,
)

User = get_user_model()


class StripeBillingWave1Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superadmin = User.objects.create_superuser(
            username="stripe_superadmin",
            email="admin@rapidopack.es",
            password="SuperStrong!Password1",
        )
        cls.owner = User.objects.create_user(
            username="owner@shop.es",
            email="owner@shop.es",
            password="Owner!Password1",
            first_name="Laura",
            is_staff=False,
        )
        cls.org = Organization.objects.create(
            name="Tienda Laura",
            slug="tienda-laura",
            owner=cls.owner,
            is_internal_store=False,
            is_active=True,
            approval_status=OrganizationApprovalStatus.APPROVED,
        )
        OrganizationMembership.objects.create(
            organization=cls.org,
            user=cls.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        cls.basic = Plan.objects.get(code="basic")
        cls.basic.stripe_price_id = "price_basic_test_990"
        cls.basic.save(update_fields=["stripe_price_id"])

        cls.pro = Plan.objects.get(code="solo-pro")
        cls.pro.is_active = True
        cls.pro.is_public = True
        cls.pro.stripe_price_id = "price_pro_test_1900"
        cls.pro.save(update_fields=["is_active", "is_public", "stripe_price_id"])

        cls.free_trial = Plan.objects.get(code="free-trial")

        cls.sub = get_or_create_subscription(
            cls.org,
            default_status=SubscriptionStatus.PENDING_CHECKOUT,
            default_billing_provider=BillingProvider.STRIPE,
            default_credits=0,
        )

    def test_migration_0048_seeds_essential_and_grandfathers_free_trial(self):
        self.assertEqual(self.basic.name, "Essential")
        self.assertEqual(self.basic.name_es, "Esencial")
        self.assertTrue(self.basic.is_default)
        self.assertTrue(self.basic.is_active)
        self.assertTrue(self.basic.is_public)
        self.assertEqual(self.basic.monthly_price_eur, Decimal("9.90"))
        self.assertEqual(self.basic.trial_period_days, 14)
        self.assertEqual(self.basic.trial_ai_credits, 20)
        self.assertEqual(self.basic.effective_trial_ai_credits, 20)
        self.assertEqual(self.basic.max_active_products, 50)
        self.assertEqual(self.basic.monthly_ai_credits, 100)

        self.assertFalse(self.free_trial.is_default)
        self.assertFalse(self.free_trial.is_public)
        self.assertTrue(self.free_trial.is_active)
        self.assertEqual(self.pro.trial_period_days, 0)

    def test_canonical_email_normalization_and_repeat_trial_blocking(self):
        self.assertEqual(canonicalize_email("  J.Doe+promo1@GoogleMail.com "), "jdoe@gmail.com")
        self.assertEqual(canonicalize_email("ana.shop+2@empresa.es"), "ana.shop@empresa.es")

        TrialRedemption.objects.create(
            email_hash=hash_trial_email("jdoe@gmail.com"),
            plan_code="basic",
        )
        eligible_alias, reason_alias = is_trial_eligible(None, "j.d.o.e+test2@gmail.com", self.basic)
        self.assertFalse(eligible_alias)
        self.assertEqual(reason_alias, "email_used")

        eligible_fresh, reason_fresh = is_trial_eligible(self.org, "owner@shop.es", self.basic)
        self.assertTrue(eligible_fresh)
        self.assertEqual(reason_fresh, "eligible")

        eligible_pro, reason_pro = is_trial_eligible(self.org, "owner@shop.es", self.pro)
        self.assertFalse(eligible_pro)
        self.assertEqual(reason_pro, "plan_has_no_trial")

    @override_settings(
        STRIPE_SECRET_KEY="sk_test_mock_key",
        STRIPE_IVA_TAX_RATE_ID="txr_iva_21",
    )
    @patch("inventory.services.stripe_service.stripe.checkout.Session.create")
    @patch("inventory.services.stripe_service.stripe.Customer.create")
    def test_checkout_session_builder_trials_iva_nif_and_coupon_mutual_exclusivity(
        self, mock_cust_create, mock_sess_create
    ):
        mock_cust_create.return_value = {"id": "cus_test_123"}
        mock_sess_create.return_value = {"id": "cs_test_1", "url": "https://checkout.stripe.com/c/pay/cs_test_1"}

        # 1. Eligible Basic trial -> card upfront, 14d trial, 21% IVA, tax_id_collection, promo codes ON
        res = create_checkout_session(
            organization=self.org,
            plan=self.basic,
            user_email=self.owner.email,
            success_url="https://rapidopack.es/billing/success/",
            cancel_url="https://rapidopack.es/billing/subscribe/?canceled=1",
            lang="es",
        )
        self.assertTrue(res["grant_trial"])
        kw = mock_sess_create.call_args.kwargs
        self.assertEqual(kw["payment_method_collection"], "always")
        self.assertEqual(kw["billing_address_collection"], "required")
        self.assertEqual(kw["tax_id_collection"], {"enabled": True})
        self.assertEqual(kw["customer_update"], {"address": "auto", "name": "auto"})
        self.assertEqual(kw["locale"], "es")
        self.assertEqual(kw["subscription_data"]["trial_period_days"], 14)
        self.assertEqual(kw["subscription_data"]["default_tax_rates"], ["txr_iva_21"])
        self.assertTrue(kw["allow_promotion_codes"])
        self.assertNotIn("discounts", kw)

        # 2. Plan with stripe_coupon_id -> uses discounts and omits allow_promotion_codes (Stripe API invariant)
        mock_sess_create.reset_mock()
        self.pro.stripe_coupon_id = "coupon_launch_20"
        self.pro.save(update_fields=["stripe_coupon_id"])
        res_pro = create_checkout_session(
            organization=self.org,
            plan=self.pro,
            user_email=self.owner.email,
            success_url="https://rapidopack.es/billing/success/",
            cancel_url="https://rapidopack.es/billing/subscribe/?canceled=1",
            lang="en",
        )
        self.assertFalse(res_pro["grant_trial"])
        kw_pro = mock_sess_create.call_args.kwargs
        self.assertEqual(kw_pro["discounts"], [{"coupon": "coupon_launch_20"}])
        self.assertNotIn("allow_promotion_codes", kw_pro)
        self.assertNotIn("trial_period_days", kw_pro["subscription_data"])

        # 3. Repeat email on Basic -> skips trial_period_days
        mock_sess_create.reset_mock()
        TrialRedemption.objects.create(email_hash=hash_trial_email(self.owner.email), plan_code="basic")
        res_repeat = create_checkout_session(
            organization=self.org,
            plan=self.basic,
            user_email=self.owner.email,
            success_url="https://rapidopack.es/billing/success/",
            cancel_url="https://rapidopack.es/billing/subscribe/?canceled=1",
        )
        self.assertFalse(res_repeat["grant_trial"])
        self.assertNotIn("trial_period_days", mock_sess_create.call_args.kwargs["subscription_data"])

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        STRIPE_SECRET_KEY="sk_test_mock_key",
        STRIPE_WEBHOOK_SECRET="whsec_test_secret",
    )
    def test_webhook_lifecycle_idempotency_zero_trial_invoice_guard_and_trial_reminder(self):
        webhook_url = reverse("inventory:stripe_webhook")
        now_ts = int(timezone.now().timestamp())
        trial_end_ts = int((timezone.now() + timedelta(days=14)).timestamp())
        period_end_ts = int((timezone.now() + timedelta(days=30)).timestamp())

        # Invalid signature -> 400
        with patch(
            "inventory.services.stripe_service.stripe.Webhook.construct_event",
            side_effect=stripe.SignatureVerificationError("bad sig", "sig"),
        ):
            bad_resp = self.client.post(
                webhook_url,
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="bad",
            )
            self.assertEqual(bad_resp.status_code, 400)

        # 1. checkout.session.completed (trialing) -> grants 20 trial credits ONCE + records TrialRedemption
        checkout_evt = {
            "id": "evt_checkout_1",
            "type": "checkout.session.completed",
            "livemode": False,
            "data": {
                "object": {
                    "id": "cs_1",
                    "customer": "cus_laura",
                    "subscription": "sub_laura",
                    "status": "complete",
                    "client_reference_id": str(self.org.pk),
                    "metadata": {"organization_id": str(self.org.pk), "plan_code": "basic"},
                    "customer_details": {"email": "laura+checkout@gmail.com"},
                }
            },
        }
        stripe_sub_trialing = {
            "id": "sub_laura",
            "customer": "cus_laura",
            "status": "trialing",
            "trial_end": trial_end_ts,
            "current_period_start": now_ts,
            "current_period_end": trial_end_ts,
            "cancel_at_period_end": False,
            "metadata": {"organization_id": str(self.org.pk), "plan_code": "basic"},
            "items": {"data": [{"id": "si_1", "price": {"id": "price_basic_test_990"}}]},
        }
        with (
            patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=checkout_evt),
            patch("inventory.services.stripe_service.stripe.Subscription.retrieve", return_value=stripe_sub_trialing),
        ):
            resp1 = self.client.post(webhook_url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=1")
            self.assertEqual(resp1.status_code, 200)
            # Replay same event_id -> idempotent no-op
            resp1_dup = self.client.post(webhook_url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=1")
            self.assertEqual(resp1_dup.status_code, 200)

        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, SubscriptionStatus.TRIALING)
        self.assertEqual(self.sub.ai_credits_balance, 20)
        self.assertTrue(self.sub.has_used_trial)
        self.assertEqual(AICreditLedger.objects.filter(organization=self.org, action_key="trial_grant").count(), 1)
        self.assertTrue(TrialRedemption.objects.filter(email_hash=hash_trial_email("owner@shop.es")).exists())
        self.assertTrue(TrialRedemption.objects.filter(email_hash=hash_trial_email("laura+checkout@gmail.com")).exists())

        # Consume 5 trial credits so balance = 15
        consume_credits(self.org, "intake_identify", user=self.owner)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.ai_credits_balance, 19)

        # 2. €0 trial invoice.paid MUST NOT unlock/recharge full 100 monthly credits
        zero_inv_evt = {
            "id": "evt_inv_zero",
            "type": "invoice.paid",
            "livemode": False,
            "data": {
                "object": {
                    "id": "in_zero_trial",
                    "customer": "cus_laura",
                    "subscription": "sub_laura",
                    "amount_paid": 0,
                    "currency": "eur",
                    "billing_reason": "subscription_create",
                }
            },
        }
        with (
            patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=zero_inv_evt),
            patch("inventory.services.stripe_service.stripe.Subscription.retrieve", return_value=stripe_sub_trialing),
        ):
            resp_zero = self.client.post(webhook_url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=2")
            self.assertEqual(resp_zero.status_code, 200)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, SubscriptionStatus.TRIALING)
        self.assertEqual(self.sub.ai_credits_balance, 19)

        # 3. customer.subscription.trial_will_end -> sends reminder email to Owner
        trial_warn_evt = {
            "id": "evt_trial_warn",
            "type": "customer.subscription.trial_will_end",
            "livemode": False,
            "data": {"object": stripe_sub_trialing},
        }
        with patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=trial_warn_evt):
            resp_warn = self.client.post(webhook_url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=3")
            self.assertEqual(resp_warn.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("owner@shop.es", mail.outbox[0].to)

        # 4. Paid invoice.paid (€9.90 + 21% IVA = 1198 cents) -> ACTIVE + unlocks full 100 monthly credits
        stripe_sub_active = {
            **stripe_sub_trialing,
            "status": "active",
            "current_period_start": trial_end_ts,
            "current_period_end": period_end_ts,
        }
        paid_inv_evt = {
            "id": "evt_inv_paid_1",
            "type": "invoice.paid",
            "livemode": False,
            "data": {
                "object": {
                    "id": "in_paid_1",
                    "customer": "cus_laura",
                    "parent": {"subscription_details": {"subscription": "sub_laura"}},
                    "amount_paid": 1198,
                    "currency": "eur",
                    "billing_reason": "subscription_cycle",
                }
            },
        }
        with (
            patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=paid_inv_evt),
            patch("inventory.services.stripe_service.stripe.Subscription.retrieve", return_value=stripe_sub_active),
        ):
            resp_paid = self.client.post(webhook_url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=4")
            self.assertEqual(resp_paid.status_code, 200)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, SubscriptionStatus.ACTIVE)
        self.assertEqual(self.sub.ai_credits_balance, 100)
        self.assertEqual(self.sub.last_paid_invoice_id, "in_paid_1")

        # 5. invoice.payment_failed -> PAST_DUE + blocks AI credits + renders #billingPastDueBanner
        fail_inv_evt = {
            "id": "evt_inv_fail",
            "type": "invoice.payment_failed",
            "livemode": False,
            "data": {"object": {"id": "in_fail_1", "customer": "cus_laura", "subscription": "sub_laura"}},
        }
        with patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=fail_inv_evt):
            self.assertEqual(
                self.client.post(webhook_url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=5").status_code,
                200,
            )
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, SubscriptionStatus.PAST_DUE)
        with self.assertRaises(InsufficientCreditsError):
            consume_credits(self.org, "intake_identify", user=self.owner)

        self.client.force_login(self.owner)
        acct_resp = self.client.get(reverse("inventory:account_dashboard"))
        self.assertContains(acct_resp, 'id="billingPastDueBanner"')
        self.assertContains(acct_resp, 'id="accountBillingAlertBanner"')

        # 6. customer.subscription.deleted -> CANCELED + 0 credits
        del_evt = {
            "id": "evt_sub_del",
            "type": "customer.subscription.deleted",
            "livemode": False,
            "data": {"object": stripe_sub_active},
        }
        with patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=del_evt):
            self.assertEqual(
                self.client.post(webhook_url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=6").status_code,
                200,
            )
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, SubscriptionStatus.CANCELED)
        self.assertEqual(self.sub.ai_credits_balance, 0)
        self.assertEqual(StripeWebhookEvent.objects.filter(status=StripeWebhookStatus.PROCESSED).count(), 6)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        STRIPE_SECRET_KEY="sk_test_mock_key",
    )
    def test_pending_checkout_gate_portal_and_success_fallback_sync(self):
        self.client.force_login(self.owner)

        # PENDING_CHECKOUT redirects operational HTML views to /billing/subscribe/ and returns 402 JSON on AI endpoints
        dash_resp = self.client.get(reverse("inventory:dashboard"))
        self.assertRedirects(dash_resp, reverse("inventory:billing_subscribe"))

        intake_resp = self.client.get(reverse("inventory:intake"))
        self.assertRedirects(intake_resp, reverse("inventory:billing_subscribe"))

        ai_resp = self.client.post(reverse("inventory:intake_identify"), {})
        self.assertEqual(ai_resp.status_code, 402)
        self.assertEqual(json.loads(ai_resp.content)["billing_url"], reverse("inventory:billing_subscribe"))

        # Account & Billing Subscribe remain accessible
        sub_page = self.client.get(reverse("inventory:billing_subscribe"))
        self.assertEqual(sub_page.status_code, 200)
        self.assertContains(sub_page, "+ 21% VAT")
        self.assertContains(sub_page, "9.90")
        self.assertEqual(self.client.get(reverse("inventory:account_dashboard")).status_code, 200)

        # Pending approval workspace MUST still get 403 (cannot bypass approval into /billing/subscribe/)
        self.org.approval_status = OrganizationApprovalStatus.PENDING
        self.org.save(update_fields=["approval_status"])
        self.assertEqual(self.client.get(reverse("inventory:dashboard")).status_code, 403)
        self.org.approval_status = OrganizationApprovalStatus.APPROVED
        self.org.save(update_fields=["approval_status"])

        # /billing/success/?session_id=... performs idempotent fallback sync
        trial_end_ts = int((timezone.now() + timedelta(days=14)).timestamp())
        mock_session = {
            "id": "cs_fallback_1",
            "customer": "cus_fb_1",
            "client_reference_id": str(self.org.pk),
            "metadata": {"organization_id": str(self.org.pk), "plan_code": "basic"},
            "customer_details": {"email": self.owner.email},
            "subscription": {
                "id": "sub_fb_1",
                "customer": "cus_fb_1",
                "status": "trialing",
                "trial_end": trial_end_ts,
                "current_period_start": int(timezone.now().timestamp()),
                "current_period_end": trial_end_ts,
                "cancel_at_period_end": False,
                "metadata": {"organization_id": str(self.org.pk), "plan_code": "basic"},
                "items": {"data": [{"id": "si_fb", "price": {"id": "price_basic_test_990"}}]},
            },
        }
        with patch("inventory.services.stripe_service.stripe.checkout.Session.retrieve", return_value=mock_session):
            ok_resp = self.client.get(reverse("inventory:billing_success") + "?session_id=cs_fallback_1")
            self.assertRedirects(ok_resp, reverse("inventory:dashboard"))

        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, SubscriptionStatus.TRIALING)
        self.assertEqual(self.sub.ai_credits_balance, 20)

        # Account shows trial countdown + Manage Billing portal button
        acct = self.client.get(reverse("inventory:account_dashboard"))
        self.assertContains(acct, 'id="accountTrialBanner"')
        self.assertContains(acct, 'id="manageBillingPortalBtn"')

        with patch(
            "inventory.services.stripe_service.stripe.billing_portal.Session.create",
            return_value={"id": "bps_1", "url": "https://billing.stripe.com/session/bps_1"},
        ):
            portal_resp = self.client.post(reverse("inventory:billing_portal"))
            self.assertEqual(portal_resp.status_code, 303)
            self.assertEqual(portal_resp["Location"], "https://billing.stripe.com/session/bps_1")

    def test_standalone_internal_plan_migration_and_stripe_drift_guard(self):
        legacy_owner = User.objects.create_user(username="legacy@shop.es", email="legacy@shop.es", password="pw")
        legacy_org = Organization.objects.create(name="Legacy Shop", slug="legacy-shop", owner=legacy_owner)
        legacy_sub = Subscription.objects.create(
            organization=legacy_org,
            plan=self.free_trial,
            status=SubscriptionStatus.TRIALING,
            billing_provider=BillingProvider.MANUAL,
            ai_credits_balance=42,
        )

        # Migrate manual legacy workspace onto basic WITHOUT disabling free-trial
        res = migrate_plan_workspaces(
            self.free_trial,
            self.basic,
            sync_credits=False,
            acting_user=self.superadmin,
        )
        self.assertEqual(res["migrated_count"], 1)
        legacy_sub.refresh_from_db()
        self.free_trial.refresh_from_db()
        self.assertEqual(legacy_sub.plan_id, self.basic.pk)
        self.assertEqual(legacy_sub.ai_credits_balance, 42)
        self.assertTrue(self.free_trial.is_active)

        # Active Stripe-billed subscription is BLOCKED unless detach_stripe=True
        legacy_sub.billing_provider = BillingProvider.STRIPE
        legacy_sub.stripe_subscription_id = "sub_active_guard"
        legacy_sub.status = SubscriptionStatus.ACTIVE
        legacy_sub.save()

        with self.assertRaises(PlanValidationError):
            migrate_plan_workspaces(self.basic, self.pro, detach_stripe=False)

        self.client.force_login(self.superadmin)
        detached_resp = self.client.post(
            reverse("inventory:platform_admin_plan_migrate", kwargs={"plan_id": self.basic.pk}),
            {
                "target_plan_id": str(self.pro.pk),
                "sync_credits": "1",
                "detach_stripe": "1",
            },
            follow=True,
        )
        self.assertEqual(detached_resp.status_code, 200)
        legacy_sub.refresh_from_db()
        self.assertEqual(legacy_sub.plan_id, self.pro.pk)
        self.assertEqual(legacy_sub.billing_provider, BillingProvider.MANUAL)
        self.assertIsNone(legacy_sub.stripe_subscription_id)
        self.assertEqual(legacy_sub.ai_credits_balance, self.pro.monthly_ai_credits)
        self.assertTrue(has_feature(legacy_org, "ai_pricing"))

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
    )
    def test_platform_admin_plan_trial_offer_form_and_billing_lab_guards(self):
        # Non-superadmin gets 403
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("inventory:platform_admin_billing_lab")).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse("inventory:platform_admin_plan_migrate", kwargs={"plan_id": self.basic.pk}),
                {"target_plan_id": str(self.pro.pk)},
            ).status_code,
            403,
        )

        # Superadmin saves trial_period_days, trial_ai_credits, stripe_coupon_id, promo_badge_en/es
        self.client.force_login(self.superadmin)
        edit_resp = self.client.post(
            reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": self.basic.pk}),
            {
                "name": "Essential",
                "name_es": "Esencial",
                "description": self.basic.description,
                "description_es": self.basic.description_es,
                "monthly_price_eur": "9.90",
                "stripe_price_id": "price_basic_test_990",
                "trial_period_days": "21",
                "trial_ai_credits": "30",
                "stripe_coupon_id": "coupon_autumn",
                "promo_badge_en": "Launch Offer",
                "promo_badge_es": "Oferta Lanzamiento",
                "max_active_products": "50",
                "monthly_ai_credits": "100",
                "max_photos_per_product": "10",
                "max_ai_photos_per_product": "3",
                "max_seats": "1",
                "display_order": "10",
                "weight_intake_identify": "1",
                "weight_copywriting": "1",
                "weight_verify_compliance": "1",
                "weight_web_search_research": "3",
            },
            follow=True,
        )
        self.assertEqual(edit_resp.status_code, 200)
        self.basic.refresh_from_db()
        self.assertEqual(self.basic.trial_period_days, 21)
        self.assertEqual(self.basic.trial_ai_credits, 30)
        self.assertEqual(self.basic.stripe_coupon_id, "coupon_autumn")
        self.assertEqual(self.basic.promo_badge_es, "Oferta Lanzamiento")

        # Live key locks interactive Sandbox buttons (403)
        with override_settings(STRIPE_SECRET_KEY="sk_live_mock_key"):
            lab_live = self.client.get(reverse("inventory:platform_admin_billing_lab"))
            self.assertEqual(lab_live.status_code, 200)
            self.assertContains(lab_live, "LIVE MODE (SIMULATIONS LOCKED)")
            self.assertEqual(
                self.client.post(
                    reverse("inventory:platform_admin_billing_test_checkout"),
                    {"plan_id": str(self.basic.pk)},
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(reverse("inventory:platform_admin_billing_reset_sandbox")).status_code,
                403,
            )

        # Sandbox key unlocks parity check, test checkout, and sandbox reset
        with override_settings(
            STRIPE_SECRET_KEY="sk_test_sandbox_key",
            STRIPE_IVA_TAX_RATE_ID="txr_iva_21",
        ):
            with (
                patch(
                    "inventory.services.stripe_service.stripe.Price.retrieve",
                    side_effect=[
                        {"active": True, "currency": "eur", "unit_amount": 990, "recurring": {"interval": "month"}},
                        {"active": True, "currency": "eur", "unit_amount": 1900, "recurring": {"interval": "month"}},
                    ],
                ),
                patch(
                    "inventory.services.stripe_service.stripe.Coupon.retrieve",
                    return_value={"valid": True, "percent_off": 20},
                ),
                patch(
                    "inventory.services.stripe_service.stripe.TaxRate.retrieve",
                    return_value={"active": True, "percentage": 21.0, "inclusive": False},
                ),
            ):
                parity_resp = self.client.post(
                    reverse("inventory:platform_admin_billing_verify_plans"),
                    follow=True,
                )
                self.assertEqual(parity_resp.status_code, 200)
                self.assertContains(parity_resp, 'id="parityReportBox"')
                self.assertContains(parity_resp, "OK (21% VAT tax-exclusive active)")

            with (
                patch("inventory.services.stripe_service.stripe.Customer.create", return_value={"id": "cus_sb_1"}),
                patch(
                    "inventory.services.stripe_service.stripe.checkout.Session.create",
                    return_value={"id": "cs_sb_1", "url": "https://checkout.stripe.com/c/pay/cs_sb_1"},
                ) as mock_sb_checkout,
            ):
                sb_resp = self.client.post(
                    reverse("inventory:platform_admin_billing_test_checkout"),
                    {"plan_id": str(self.basic.pk), "simulate_repeat_email": "1"},
                )
                self.assertEqual(sb_resp.status_code, 303)
                self.assertNotIn("trial_period_days", mock_sb_checkout.call_args.kwargs["subscription_data"])

            reset_resp = self.client.post(
                reverse("inventory:platform_admin_billing_reset_sandbox"),
                follow=True,
            )
            self.assertEqual(reset_resp.status_code, 200)

    @override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront")
    def test_storefront_mode_isolates_billing_routes_with_404_and_zero_extra_queries(self):
        self.assertEqual(
            self.client.post(
                reverse("inventory:stripe_webhook"),
                data=b"{}",
                content_type="application/json",
            ).status_code,
            404,
        )
        self.client.force_login(self.superadmin)
        for route_name in (
            "inventory:billing_subscribe",
            "inventory:billing_success",
            "inventory:platform_admin_billing_lab",
        ):
            self.assertEqual(self.client.get(reverse(route_name)).status_code, 404)

        # Storefront public catalog makes zero Subscription/PENDING_CHECKOUT middleware queries
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get("/tienda/")
        self.assertEqual(resp.status_code, 200)
        sql = " ".join(q["sql"] for q in ctx.captured_queries).lower()
        self.assertNotIn("inventory_trialredemption", sql)
        self.assertNotIn("inventory_stripewebhookevent", sql)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_portal_upgrade_price_id_overrides_stale_metadata_plan_code(self):
        sub = Subscription.objects.get(organization=self.org)
        sub.plan = self.basic
        sub.billing_provider = BillingProvider.STRIPE
        sub.stripe_customer_id = "cus_upgrade_1"
        sub.stripe_subscription_id = "sub_upgrade_1"
        sub.stripe_price_id = "price_basic_test_990"
        sub.status = SubscriptionStatus.ACTIVE
        sub.ai_credits_balance = 42
        sub.save()

        sub_updated_event = {
            "id": "evt_portal_upg_1",
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "id": "sub_upgrade_1",
                    "customer": "cus_upgrade_1",
                    "status": "active",
                    "metadata": {"organization_id": str(self.org.pk), "plan_code": "basic"},
                    "items": {"data": [{"price": {"id": "price_pro_test_1900"}}]},
                }
            },
        }
        with (
            override_settings(STRIPE_SECRET_KEY="sk_test_123", STRIPE_WEBHOOK_SECRET="whsec_123"),
            patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=sub_updated_event),
        ):
            r1 = self.client.post(
                reverse("inventory:stripe_webhook"),
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
            )
            self.assertEqual(r1.status_code, 200)

        sub.refresh_from_db()
        self.assertEqual(sub.plan.code, "solo-pro")
        self.assertEqual(sub.stripe_price_id, "price_pro_test_1900")

        paid_event = {
            "id": "evt_portal_inv_1",
            "type": "invoice.paid",
            "data": {
                "object": {
                    "id": "in_portal_upg_1",
                    "customer": "cus_upgrade_1",
                    "subscription": "sub_upgrade_1",
                    "amount_paid": 1900,
                    "currency": "eur",
                    "billing_reason": "subscription_update",
                }
            },
        }
        with (
            override_settings(STRIPE_SECRET_KEY="sk_test_123", STRIPE_WEBHOOK_SECRET="whsec_123"),
            patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=paid_event),
            patch(
                "inventory.services.stripe_service.stripe.Subscription.retrieve",
                return_value={
                    "id": "sub_upgrade_1",
                    "customer": "cus_upgrade_1",
                    "status": "active",
                    "metadata": {"plan_code": "basic"},
                    "items": {"data": [{"price": {"id": "price_pro_test_1900"}}]},
                },
            ),
        ):
            r2 = self.client.post(
                reverse("inventory:stripe_webhook"),
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
            )
            self.assertEqual(r2.status_code, 200)

        sub.refresh_from_db()
        self.assertEqual(sub.plan.code, "solo-pro")
        self.assertEqual(sub.ai_credits_balance, 500)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_existing_stripe_subscriber_routes_plan_switches_through_portal(self):
        sub = Subscription.objects.get(organization=self.org)
        sub.plan = self.basic
        sub.billing_provider = BillingProvider.STRIPE
        sub.stripe_customer_id = "cus_portal_route_1"
        sub.stripe_subscription_id = "sub_portal_route_1"
        sub.stripe_price_id = "price_basic_test_990"
        sub.status = SubscriptionStatus.ACTIVE
        sub.save()

        self.client.force_login(self.owner)
        with override_settings(STRIPE_SECRET_KEY="sk_test_123"):
            page = self.client.get(reverse("inventory:billing_subscribe"))
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, 'id="portalSwitchBtn-solo-pro"')
            self.assertNotContains(page, 'id="checkoutBtn-solo-pro"')

            with (
                patch(
                    "inventory.services.stripe_service.stripe.Subscription.retrieve",
                    return_value={"id": "sub_portal_route_1", "items": {"data": [{"id": "si_123"}]}},
                ),
                patch(
                    "inventory.services.stripe_service.stripe.billing_portal.Session.create",
                    return_value={"id": "bps_switch_1", "url": "https://billing.stripe.com/session/bps_switch_1"},
                ) as mock_portal,
                patch("inventory.services.stripe_service.stripe.checkout.Session.create") as mock_checkout,
            ):
                resp = self.client.post(
                    reverse("inventory:billing_checkout"),
                    {"plan_id": str(self.pro.pk)},
                )
                self.assertEqual(resp.status_code, 303)
                self.assertEqual(resp["Location"], "https://billing.stripe.com/session/bps_switch_1")
                mock_portal.assert_called_once()
                mock_checkout.assert_not_called()

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_stale_subscription_webhooks_do_not_overwrite_newer_active_subscription(self):
        sub = Subscription.objects.get(organization=self.org)
        sub.plan = self.pro
        sub.billing_provider = BillingProvider.STRIPE
        sub.stripe_customer_id = "cus_stale_guard"
        sub.stripe_subscription_id = "sub_new_live"
        sub.stripe_price_id = "price_pro_test_1900"
        sub.status = SubscriptionStatus.ACTIVE
        sub.ai_credits_balance = 250
        sub.save()

        stale_events = [
            {
                "id": "evt_stale_del",
                "type": "customer.subscription.deleted",
                "data": {"object": {"id": "sub_old_dead", "customer": "cus_stale_guard", "status": "canceled"}},
            },
            {
                "id": "evt_stale_fail",
                "type": "invoice.payment_failed",
                "data": {
                    "object": {
                        "id": "in_old_fail",
                        "customer": "cus_stale_guard",
                        "subscription": "sub_old_dead",
                    }
                },
            },
            {
                "id": "evt_stale_upd",
                "type": "customer.subscription.updated",
                "data": {
                    "object": {
                        "id": "sub_old_dead",
                        "customer": "cus_stale_guard",
                        "status": "past_due",
                        "items": {"data": [{"price": {"id": "price_basic_test_990"}}]},
                    }
                },
            },
        ]
        with override_settings(STRIPE_SECRET_KEY="sk_test_123", STRIPE_WEBHOOK_SECRET="whsec_123"):
            for evt in stale_events:
                with patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=evt):
                    resp = self.client.post(
                        reverse("inventory:stripe_webhook"),
                        data=b"{}",
                        content_type="application/json",
                        HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
                    )
                    self.assertEqual(resp.status_code, 200)

        sub.refresh_from_db()
        self.assertEqual(sub.status, SubscriptionStatus.ACTIVE)
        self.assertEqual(sub.plan.code, "solo-pro")
        self.assertEqual(sub.stripe_subscription_id, "sub_new_live")
        self.assertEqual(sub.ai_credits_balance, 250)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_assistant_cannot_invoke_checkout_or_portal_and_sees_manager_notice(self):
        assistant = User.objects.create_user(
            username="assist@shop.es",
            email="assist@shop.es",
            password="Assist!Password1",
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=assistant,
            role=OrganizationRole.ASSISTANT,
            is_active=True,
        )
        sub = Subscription.objects.get(organization=self.org)
        sub.stripe_customer_id = "cus_assist_1"
        sub.status = SubscriptionStatus.ACTIVE
        sub.save()

        self.client.force_login(assistant)
        with override_settings(STRIPE_SECRET_KEY="sk_test_123"):
            self.assertEqual(
                self.client.post(reverse("inventory:billing_checkout"), {"plan_id": str(self.basic.pk)}).status_code,
                403,
            )
            self.assertEqual(self.client.post(reverse("inventory:billing_portal")).status_code, 403)

            sub_page = self.client.get(reverse("inventory:billing_subscribe"))
            self.assertEqual(sub_page.status_code, 200)
            self.assertContains(sub_page, 'id="billingManagerOnlyNotice"')
            self.assertNotContains(sub_page, 'id="checkoutBtn-basic"')

            acc_page = self.client.get(reverse("inventory:account_dashboard"))
            self.assertEqual(acc_page.status_code, 200)
            self.assertNotContains(acc_page, 'id="manageBillingPortalBtn"')
            self.assertNotContains(acc_page, 'id="upgradePlanBtn"')

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_out_of_order_zero_trial_invoice_stripe_error_retries_instead_of_unlocking(self):
        sub = Subscription.objects.get(organization=self.org)
        sub.plan = self.basic
        sub.stripe_customer_id = "cus_ooo_err"
        sub.stripe_subscription_id = ""
        sub.status = SubscriptionStatus.PENDING_CHECKOUT
        sub.ai_credits_balance = 0
        sub.save()

        evt = {
            "id": "evt_ooo_err_1",
            "type": "invoice.paid",
            "data": {
                "object": {
                    "id": "in_ooo_zero",
                    "customer": "cus_ooo_err",
                    "subscription": "sub_ooo_1",
                    "amount_paid": 0,
                    "currency": "eur",
                    "billing_reason": "subscription_create",
                }
            },
        }
        with (
            override_settings(STRIPE_SECRET_KEY="sk_test_123", STRIPE_WEBHOOK_SECRET="whsec_123"),
            patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=evt),
            patch(
                "inventory.services.stripe_service.stripe.Subscription.retrieve",
                side_effect=stripe.APIConnectionError("transient outage"),
            ),
        ):
            resp = self.client.post(
                reverse("inventory:stripe_webhook"),
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
            )
            self.assertEqual(resp.status_code, 500)

        sub.refresh_from_db()
        self.assertEqual(sub.status, SubscriptionStatus.PENDING_CHECKOUT)
        self.assertEqual(sub.ai_credits_balance, 0)
        evt_row = StripeWebhookEvent.objects.get(event_id="evt_ooo_err_1")
        self.assertEqual(evt_row.status, StripeWebhookStatus.FAILED)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_direct_pay_billing_success_grants_credits_immediately_and_dedups_invoice(self):
        sub = Subscription.objects.get(organization=self.org)
        sub.plan = self.basic
        sub.status = SubscriptionStatus.PENDING_CHECKOUT
        sub.ai_credits_balance = 0
        sub.save()

        self.client.force_login(self.owner)
        session_payload = {
            "id": "cs_direct_1",
            "customer": "cus_direct_1",
            "metadata": {"organization_id": str(self.org.pk), "plan_code": "solo-pro"},
            "customer_details": {"email": "owner@shop.es"},
            "subscription": {
                "id": "sub_direct_1",
                "customer": "cus_direct_1",
                "status": "active",
                "metadata": {"plan_code": "solo-pro"},
                "items": {"data": [{"price": {"id": "price_pro_test_1900"}}]},
                "latest_invoice": {
                    "id": "in_direct_1",
                    "status": "paid",
                    "amount_paid": 2299,
                },
            },
        }
        with (
            override_settings(STRIPE_SECRET_KEY="sk_test_123", STRIPE_WEBHOOK_SECRET="whsec_123"),
            patch("inventory.services.stripe_service.stripe.checkout.Session.retrieve", return_value=session_payload),
        ):
            resp = self.client.get(reverse("inventory:billing_success") + "?session_id=cs_direct_1")
            self.assertEqual(resp.status_code, 302)

            sub.refresh_from_db()
            self.assertEqual(sub.status, SubscriptionStatus.ACTIVE)
            self.assertEqual(sub.plan.code, "solo-pro")
            self.assertEqual(sub.ai_credits_balance, 500)
            self.assertEqual(sub.last_paid_invoice_id, "in_direct_1")

            # Subsequent invoice.paid webhook for the exact same invoice must deduplicate
            paid_evt = {
                "id": "evt_dup_inv_1",
                "type": "invoice.paid",
                "data": {
                    "object": {
                        "id": "in_direct_1",
                        "customer": "cus_direct_1",
                        "subscription": "sub_direct_1",
                        "amount_paid": 2299,
                        "currency": "eur",
                    }
                },
            }
            with patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=paid_evt):
                wh_resp = self.client.post(
                    reverse("inventory:stripe_webhook"),
                    data=b"{}",
                    content_type="application/json",
                    HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
                )
                self.assertEqual(wh_resp.status_code, 200)
            self.assertEqual(
                AICreditLedger.objects.filter(organization=self.org, action_key="stripe_cycle_reset").count(),
                1,
            )

    def test_set_plan_active_false_enforces_stripe_drift_guard(self):
        sub = Subscription.objects.get(organization=self.org)
        sub.plan = self.basic
        sub.billing_provider = BillingProvider.STRIPE
        sub.stripe_subscription_id = "sub_guard_disable"
        sub.status = SubscriptionStatus.ACTIVE
        sub.save()

        with self.assertRaises(PlanValidationError):
            set_plan_active(self.basic, active=False, target_plan=self.pro, acting_user=self.superadmin)
        self.basic.refresh_from_db()
        self.assertTrue(self.basic.is_active)

        result = set_plan_active(
            self.basic,
            active=False,
            target_plan=self.pro,
            sync_credits=True,
            detach_stripe=True,
            acting_user=self.superadmin,
        )
        self.assertEqual(result["migrated_count"], 1)
        sub.refresh_from_db()
        self.assertEqual(sub.plan.code, "solo-pro")
        self.assertEqual(sub.billing_provider, BillingProvider.MANUAL)
        self.assertIsNone(sub.stripe_subscription_id)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True)
    def test_billing_subscribe_spanish_translates_iva_subtitle_and_hides_provider_name(self):
        self.client.force_login(self.owner)
        with override_settings(STRIPE_SECRET_KEY="sk_test_123"):
            for lang_code, expected_text in (("es", "Pago online seguro"), ("en", "Secure online payment")):
                self.client.cookies["django_language"] = lang_code
                resp_sub = self.client.get(reverse("inventory:billing_subscribe"), HTTP_ACCEPT_LANGUAGE=lang_code)
                self.assertEqual(resp_sub.status_code, 200)
                self.assertContains(resp_sub, expected_text)
                html_sub = resp_sub.content.decode("utf-8")
                self.assertNotIn("stripe", html_sub.lower())
                if lang_code == "es":
                    self.assertNotContains(resp_sub, "Secure online payment")
                    self.assertIn("21% IVA", html_sub)
                    self.assertNotIn("21% VAT", html_sub)
                else:
                    self.assertIn("21% VAT", html_sub)
                    self.assertNotIn("21% IVA", html_sub)

                resp_acc = self.client.get(reverse("inventory:account_dashboard"), HTTP_ACCEPT_LANGUAGE=lang_code)
                self.assertEqual(resp_acc.status_code, 200)
                html_acc = resp_acc.content.decode("utf-8")
                self.assertNotIn("stripe", html_acc.lower())
                if lang_code == "es":
                    self.assertContains(resp_acc, "Propietario")
                    self.assertNotIn(">Owner<", html_acc)
                    self.assertNotIn(">ACTIVE<", html_acc)
                else:
                    self.assertContains(resp_acc, "Owner")
                    self.assertNotIn("21% IVA", html_acc)

            self.client.logout()
            for lang_code in ("es", "en"):
                self.client.cookies["django_language"] = lang_code
                for url in (
                    reverse("saas_landing"),
                    reverse("inventory:register"),
                    reverse("inventory:password_reset"),
                ):
                    pub_resp = self.client.get(url, HTTP_ACCEPT_LANGUAGE=lang_code)
                    self.assertEqual(pub_resp.status_code, 200)
                    html_pub = pub_resp.content.decode("utf-8")
                    self.assertNotIn("stripe", html_pub.lower())
                    self.assertNotIn("tu@tienda.es", html_pub)
                    if lang_code == "en":
                        self.assertNotIn("IVA", html_pub)
                    else:
                        self.assertNotIn("VAT", html_pub)


class EarlyTrialConversionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superadmin = User.objects.create_superuser(
            username="early_superadmin",
            email="early_admin@rapidopack.es",
            password="SuperStrong!Password1",
        )
        cls.owner = User.objects.create_user(
            username="early_owner@shop.es",
            email="early_owner@shop.es",
            password="Owner!Password1",
            first_name="Sofía",
            is_staff=False,
        )
        cls.assistant = User.objects.create_user(
            username="early_assistant@shop.es",
            email="early_assistant@shop.es",
            password="Assistant!Password1",
            is_staff=False,
        )
        cls.org = Organization.objects.create(
            name="Tienda Sofía",
            slug="tienda-sofia",
            owner=cls.owner,
            is_internal_store=False,
            is_active=True,
            approval_status=OrganizationApprovalStatus.APPROVED,
        )
        OrganizationMembership.objects.create(
            organization=cls.org,
            user=cls.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        OrganizationMembership.objects.create(
            organization=cls.org,
            user=cls.assistant,
            role=OrganizationRole.ASSISTANT,
            is_active=True,
        )
        cls.basic = Plan.objects.get(code="basic")
        cls.basic.stripe_price_id = "price_basic_990"
        cls.basic.save(update_fields=["stripe_price_id"])

    def _make_trialing_sub(self, *, credits=0, cancel_at_period_end=False):
        sub = get_or_create_subscription(self.org)
        sub.plan = self.basic
        sub.billing_provider = BillingProvider.STRIPE
        sub.stripe_customer_id = "cus_early_1"
        sub.stripe_subscription_id = "sub_early_1"
        sub.stripe_price_id = "price_basic_990"
        sub.status = SubscriptionStatus.TRIALING
        sub.trial_end = timezone.now() + timedelta(days=11)
        sub.cancel_at_period_end = cancel_at_period_end
        sub.has_used_trial = True
        sub.ai_credits_balance = credits
        sub.ai_credits_used_period = 20 - credits
        sub.save()
        return sub

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, STRIPE_SECRET_KEY="sk_test_123")
    def test_end_trial_immediate_paid_unlocks_monthly_credits_no_rollover_and_webhook_idempotent(self):
        from inventory.services.stripe_service import end_trial_and_pay_now, process_stripe_webhook

        sub = self._make_trialing_sub(credits=15, cancel_at_period_end=True)
        now_ts = int(timezone.now().timestamp())
        end_ts = now_ts + 30 * 86400
        mock_sub_modify_resp = {
            "id": "sub_early_1",
            "customer": "cus_early_1",
            "status": "active",
            "current_period_start": now_ts,
            "current_period_end": end_ts,
            "trial_end": now_ts,
            "cancel_at_period_end": False,
            "items": {"data": [{"price": {"id": "price_basic_990"}}]},
            "metadata": {"plan_code": "basic"},
            "latest_invoice": {"id": "in_early_paid_1", "status": "paid", "amount_paid": 1198},
        }
        with (
            patch(
                "inventory.services.stripe_service.stripe.Subscription.modify",
                return_value=mock_sub_modify_resp,
            ) as mock_modify,
            patch(
                "inventory.services.stripe_service.stripe.Subscription.retrieve",
                return_value=mock_sub_modify_resp,
            ),
        ):
            result = end_trial_and_pay_now(self.org)

        self.assertEqual(result["outcome"], "paid")
        self.assertEqual(result["invoice_id"], "in_early_paid_1")
        mock_modify.assert_called_once()
        self.assertEqual(mock_modify.call_args.kwargs["trial_end"], "now")
        self.assertEqual(mock_modify.call_args.kwargs["proration_behavior"], "none")
        self.assertFalse(mock_modify.call_args.kwargs["cancel_at_period_end"])

        sub.refresh_from_db()
        self.assertEqual(sub.status, SubscriptionStatus.ACTIVE)
        self.assertFalse(sub.cancel_at_period_end)
        # Resets cleanly to 100 (does NOT stack remaining 15 credits -> 115)
        self.assertEqual(sub.ai_credits_balance, 100)
        self.assertEqual(sub.ai_credits_used_period, 0)
        self.assertEqual(sub.last_paid_invoice_id, "in_early_paid_1")

        ledger_rows = AICreditLedger.objects.filter(organization=self.org, action_key="stripe_cycle_reset")
        self.assertEqual(ledger_rows.count(), 1)
        self.assertTrue(ledger_rows.first().metadata.get("early_trial_conversion"))

        # Replaying invoice.paid webhook for the exact same invoice does NOT double-credit
        webhook_event = {
            "id": "evt_early_replay_1",
            "type": "invoice.paid",
            "data": {
                "object": {
                    "id": "in_early_paid_1",
                    "customer": "cus_early_1",
                    "subscription": "sub_early_1",
                    "amount_paid": 1198,
                    "currency": "eur",
                    "billing_reason": "subscription_cycle",
                }
            },
        }
        with (
            override_settings(STRIPE_WEBHOOK_SECRET="whsec_test"),
            patch("inventory.services.stripe_service.stripe.Webhook.construct_event", return_value=webhook_event),
            patch("inventory.services.stripe_service.stripe.Subscription.retrieve", return_value=mock_sub_modify_resp),
        ):
            evt = process_stripe_webhook(b"{}", "sig")
        self.assertEqual(evt.payload_summary.get("dedup"), "already_applied")
        sub.refresh_from_db()
        self.assertEqual(sub.ai_credits_balance, 100)
        self.assertEqual(AICreditLedger.objects.filter(organization=self.org, action_key="stripe_cycle_reset").count(), 1)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, STRIPE_SECRET_KEY="sk_test_123")
    def test_end_trial_draft_invoice_finalizes_and_pays(self):
        from inventory.services.stripe_service import end_trial_and_pay_now

        sub = self._make_trialing_sub(credits=0)
        now_ts = int(timezone.now().timestamp())
        mock_sub = {
            "id": "sub_early_1",
            "customer": "cus_early_1",
            "status": "active",
            "current_period_start": now_ts,
            "current_period_end": now_ts + 30 * 86400,
            "trial_end": now_ts,
            "cancel_at_period_end": False,
            "latest_invoice": {"id": "in_draft_1", "status": "draft", "amount_paid": 0},
        }
        with (
            patch("inventory.services.stripe_service.stripe.Subscription.modify", return_value=mock_sub),
            patch("inventory.services.stripe_service.stripe.Subscription.retrieve", return_value=mock_sub),
            patch(
                "inventory.services.stripe_service.stripe.Invoice.finalize_invoice",
                return_value={"id": "in_draft_1", "status": "open", "amount_paid": 0},
            ) as mock_fin,
            patch(
                "inventory.services.stripe_service.stripe.Invoice.pay",
                return_value={"id": "in_draft_1", "status": "paid", "amount_paid": 1198},
            ) as mock_pay,
        ):
            result = end_trial_and_pay_now(self.org)

        self.assertEqual(result["outcome"], "paid")
        mock_fin.assert_called_once()
        mock_pay.assert_called_once()
        sub.refresh_from_db()
        self.assertEqual(sub.status, SubscriptionStatus.ACTIVE)
        self.assertEqual(sub.ai_credits_balance, 100)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, STRIPE_SECRET_KEY="sk_test_123")
    def test_end_trial_replayed_draft_invoice_recovers_via_invoice_retrieve(self):
        from inventory.services.stripe_service import end_trial_and_pay_now

        sub = self._make_trialing_sub(credits=0)
        now_ts = int(timezone.now().timestamp())
        mock_cached_sub = {
            "id": "sub_early_1",
            "customer": "cus_early_1",
            "status": "active",
            "current_period_start": now_ts,
            "current_period_end": now_ts + 30 * 86400,
            "trial_end": now_ts,
            "cancel_at_period_end": False,
            "latest_invoice": {"id": "in_cached_draft_1", "status": "draft", "amount_paid": 0},
        }
        with (
            patch("inventory.services.stripe_service.stripe.Subscription.modify", return_value=mock_cached_sub),
            patch("inventory.services.stripe_service.stripe.Subscription.retrieve", return_value=mock_cached_sub),
            patch(
                "inventory.services.stripe_service.stripe.Invoice.finalize_invoice",
                side_effect=stripe.InvalidRequestError("Invoice is already finalized", param=""),
            ),
            patch(
                "inventory.services.stripe_service.stripe.Invoice.retrieve",
                return_value={"id": "in_cached_draft_1", "status": "paid", "amount_paid": 1198},
            ) as mock_inv_ret,
        ):
            result = end_trial_and_pay_now(self.org)

        self.assertEqual(result["outcome"], "paid")
        mock_inv_ret.assert_called_once()
        sub.refresh_from_db()
        self.assertEqual(sub.status, SubscriptionStatus.ACTIVE)
        self.assertEqual(sub.ai_credits_balance, 100)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, STRIPE_SECRET_KEY="sk_test_123")
    def test_end_trial_3ds_card_error_redirects_to_hosted_invoice_without_unlocking_credits(self):
        sub = self._make_trialing_sub(credits=0)
        now_ts = int(timezone.now().timestamp())
        hosted_url = "https://invoice.stripe.com/i/acct_1/test_3ds_secret"
        mock_sub = {
            "id": "sub_early_1",
            "customer": "cus_early_1",
            "status": "past_due",
            "current_period_start": now_ts,
            "current_period_end": now_ts + 30 * 86400,
            "trial_end": now_ts,
            "cancel_at_period_end": False,
            "latest_invoice": {"id": "in_3ds_1", "status": "open", "hosted_invoice_url": hosted_url},
        }
        self.client.force_login(self.owner)
        with (
            patch("inventory.services.stripe_service.stripe.Subscription.modify", return_value=mock_sub),
            patch(
                "inventory.services.stripe_service.stripe.Invoice.pay",
                side_effect=stripe.CardError("Authentication required", param="", code="authentication_required"),
            ),
            patch(
                "inventory.services.stripe_service.stripe.Invoice.retrieve",
                return_value={"id": "in_3ds_1", "status": "open", "hosted_invoice_url": hosted_url},
            ),
        ):
            resp = self.client.post(reverse("inventory:billing_end_trial"), {"next": "subscribe"})

        self.assertEqual(resp.status_code, 303)
        self.assertEqual(resp["Location"], hosted_url)
        sub.refresh_from_db()
        # Monthly credits MUST NOT be pre-granted before invoice actually pays
        self.assertEqual(sub.ai_credits_balance, 0)
        self.assertEqual(sub.status, SubscriptionStatus.TRIALING)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, STRIPE_SECRET_KEY="sk_test_123")
    def test_end_trial_rbac_method_guards_and_invalid_provider(self):
        self._make_trialing_sub(credits=20)
        self.client.force_login(self.assistant)
        self.assertEqual(self.client.post(reverse("inventory:billing_end_trial")).status_code, 403)

        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("inventory:billing_end_trial")).status_code, 405)

        # Manual / non-Stripe workspace rejected cleanly
        sub = get_or_create_subscription(self.org)
        sub.billing_provider = BillingProvider.MANUAL
        sub.stripe_subscription_id = None
        sub.save()
        resp = self.client.post(reverse("inventory:billing_end_trial"), follow=True)
        self.assertRedirects(resp, reverse("inventory:account_dashboard"))
        self.assertContains(resp, "only available for online trial subscriptions")

        resp_sub_err = self.client.post(
            reverse("inventory:billing_end_trial"),
            {"next": "subscribe"},
            follow=True,
        )
        self.assertRedirects(resp_sub_err, reverse("inventory:billing_subscribe"))

        # Disabled completely in storefront mode (404)
        with override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False):
            self.assertEqual(self.client.post("/billing/end-trial/").status_code, 404)

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, STRIPE_SECRET_KEY="sk_test_123")
    def test_account_and_subscribe_ui_bilingual_and_zero_stripe_copy(self):
        # Owner with exhausted credits (0) AND active credits (20) both see CTA
        sub = self._make_trialing_sub(credits=0)
        self.client.force_login(self.owner)
        for lang_code, expected_banner, expected_sub_cta in (
            ("en", "Trial AI credits used up:", "End Trial & Activate Now"),
            ("es", "Créditos de IA de prueba agotados:", "Finalizar prueba y activar ahora"),
        ):
            self.client.cookies["django_language"] = lang_code
            acc = self.client.get(reverse("inventory:account_dashboard"), HTTP_ACCEPT_LANGUAGE=lang_code)
            self.assertEqual(acc.status_code, 200)
            self.assertContains(acc, 'id="openEndTrialModalBtn"')
            self.assertContains(acc, 'id="endTrialConfirmModal"')
            self.assertContains(acc, expected_banner)
            self.assertNotIn("stripe", acc.content.decode("utf-8").lower())

            sub_page = self.client.get(reverse("inventory:billing_subscribe"), HTTP_ACCEPT_LANGUAGE=lang_code)
            self.assertEqual(sub_page.status_code, 200)
            self.assertContains(sub_page, 'id="openEndTrialSubscribeBtn"')
            self.assertContains(sub_page, expected_sub_cta)
            self.assertNotIn("stripe", sub_page.content.decode("utf-8").lower())

        # Still visible anytime during trial even when 20 credits remain
        sub.ai_credits_balance = 20
        sub.save(update_fields=["ai_credits_balance"])
        acc_20 = self.client.get(reverse("inventory:account_dashboard"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(acc_20, 'id="openEndTrialModalBtn"')

        # Assistants never see end-trial triggers
        self.client.force_login(self.assistant)
        acc_ast = self.client.get(reverse("inventory:account_dashboard"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertNotContains(acc_ast, 'id="openEndTrialModalBtn"')
        self.assertNotContains(acc_ast, 'id="endTrialConfirmModal"')

    @override_settings(ROOT_URLCONF="config.urls_saas", IS_SAAS_MODE=True, STRIPE_SECRET_KEY="sk_test_123")
    def test_billing_lab_sandbox_end_trial_trigger_and_live_lock(self):
        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.post(reverse("inventory:platform_admin_billing_test_end_trial")).status_code,
            403,
        )

        self.client.force_login(self.superadmin)
        # Seed Sandbox scratch workspace by loading Billing Lab once
        lab_get = self.client.get(reverse("inventory:platform_admin_billing_lab"))
        self.assertEqual(lab_get.status_code, 200)
        self.assertContains(lab_get, 'id="endSandboxTrialBtn"')

        from inventory.views_platform_billing import _get_or_create_sandbox_lab_org

        sandbox_org = _get_or_create_sandbox_lab_org(self.superadmin)
        sandbox_sub = get_or_create_subscription(sandbox_org)
        sandbox_sub.plan = self.basic
        sandbox_sub.billing_provider = BillingProvider.STRIPE
        sandbox_sub.stripe_customer_id = "cus_sb_trial"
        sandbox_sub.stripe_subscription_id = "sub_sb_trial"
        sandbox_sub.status = SubscriptionStatus.TRIALING
        sandbox_sub.ai_credits_balance = 20
        sandbox_sub.save()

        # Locked under LIVE keys
        with override_settings(STRIPE_SECRET_KEY="sk_live_forbidden"):
            live_resp = self.client.post(reverse("inventory:platform_admin_billing_test_end_trial"))
            self.assertEqual(live_resp.status_code, 403)

        now_ts = int(timezone.now().timestamp())
        mock_sb_sub = {
            "id": "sub_sb_trial",
            "customer": "cus_sb_trial",
            "status": "active",
            "current_period_start": now_ts,
            "current_period_end": now_ts + 30 * 86400,
            "trial_end": now_ts,
            "cancel_at_period_end": False,
            "latest_invoice": {"id": "in_sb_paid_1", "status": "paid", "amount_paid": 1198},
        }
        with (
            patch("inventory.services.stripe_service.stripe.Subscription.modify", return_value=mock_sb_sub),
            patch("inventory.services.stripe_service.stripe.Subscription.retrieve", return_value=mock_sb_sub),
        ):
            ok_resp = self.client.post(
                reverse("inventory:platform_admin_billing_test_end_trial"),
                follow=True,
            )
        self.assertRedirects(ok_resp, reverse("inventory:platform_admin_billing_lab"))
        sandbox_sub.refresh_from_db()
        self.assertEqual(sandbox_sub.status, SubscriptionStatus.ACTIVE)
        self.assertEqual(sandbox_sub.ai_credits_balance, 100)


@override_settings(
    ROOT_URLCONF="config.urls_saas",
    IS_SAAS_MODE=True,
    APP_MODE="saas",
    TURNSTILE_ENABLED=False,
    STRIPE_SECRET_KEY="sk_test_pw_early",
)
class EarlyTrialModalResponsivePlaywrightTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from tests.helpers import start_shared_browser

        cls._browser = start_shared_browser(cls)

    def setUp(self):
        super().setUp()
        from inventory.services.entitlements_service import seed_default_plans

        seed_default_plans()
        self.owner = User.objects.create_user(
            username="pw_early@shop.es",
            email="pw_early@shop.es",
            password="password123",
            first_name="Lucía",
            is_staff=False,
        )
        self.org = Organization.objects.create(
            name="Tienda Lucía",
            slug="tienda-lucia",
            owner=self.owner,
            is_internal_store=False,
            is_active=True,
            approval_status=OrganizationApprovalStatus.APPROVED,
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        basic = Plan.objects.get(code="basic")
        basic.stripe_price_id = "price_basic_pw"
        basic.save(update_fields=["stripe_price_id"])
        sub = get_or_create_subscription(self.org)
        sub.plan = basic
        sub.billing_provider = BillingProvider.STRIPE
        sub.stripe_customer_id = "cus_pw_early"
        sub.stripe_subscription_id = "sub_pw_early"
        sub.status = SubscriptionStatus.TRIALING
        sub.trial_end = timezone.now() + timedelta(days=10)
        sub.ai_credits_balance = 0
        sub.save()

    def test_end_trial_modal_and_banners_have_zero_overflow_across_viewports(self):
        from tests.helpers import goto_authenticated, login_in_browser, open_browser_page

        for vp_name, width, height in (
            ("desktop", 1440, 900),
            ("iphone", 390, 844),
            ("oppo_a74", 360, 800),
            ("oppo_zoomed", 320, 711),
        ):
            with open_browser_page(
                self._browser,
                self,
                viewport={"width": width, "height": height},
            ) as (_ctx, page):
                login_in_browser(page, self.live_server_url, "pw_early@shop.es", "password123")
                goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:account_dashboard')}")
                page.locator("#openEndTrialModalBtn").click()
                self.assertTrue(page.locator("#endTrialConfirmModal[open]").is_visible())
                dims_acc = page.evaluate(
                    "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
                )
                self.assertLessEqual(dims_acc["sw"], dims_acc["cw"], f"/account/ overflow at {vp_name}: {dims_acc}")

                goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:billing_subscribe')}")
                page.locator("#openEndTrialSubscribeBtn").click()
                self.assertTrue(page.locator("#endTrialConfirmModal[open]").is_visible())
                dims_sub = page.evaluate(
                    "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
                )
                self.assertLessEqual(
                    dims_sub["sw"],
                    dims_sub["cw"],
                    f"/billing/subscribe/ overflow at {vp_name}: {dims_sub}",
                )
