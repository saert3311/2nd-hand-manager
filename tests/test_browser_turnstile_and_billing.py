from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from inventory.models import (
    BillingProvider,
    Organization,
    OrganizationApprovalStatus,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    SubscriptionStatus,
)
from inventory.services.entitlements_service import get_or_create_subscription
from inventory.services.turnstile_service import DUMMY_SECRET_ALWAYS_PASS

User = get_user_model()


@override_settings(
    ROOT_URLCONF="config.urls_saas",
    IS_SAAS_MODE=True,
    APP_MODE="saas",
    TURNSTILE_ENABLED=True,
    TURNSTILE_SITE_KEY="1x00000000000000000000AA",
    TURNSTILE_SECRET_KEY=DUMMY_SECRET_ALWAYS_PASS,
)
class TurnstileMultiViewportPlaywrightTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from tests.helpers import start_shared_browser

        cls._browser = start_shared_browser(cls)

    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(
            username="pw_turnstile@shop.es",
            email="pw_turnstile@shop.es",
            password="Strong!Password1",
        )

    def test_auth_routes_turnstile_responsive_and_expiry_ux(self):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        from tests.helpers import open_browser_page

        uidb64 = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        routes = [
            "/login/",
            "/register/",
            "/password-reset/",
            "/verify-email/pending/",
            f"/reset/{uidb64}/{token}/",
        ]
        viewports = [
            ("desktop", 1440, 900),
            ("iphone", 390, 844),
            ("oppo_a74", 360, 800),
            ("oppo_zoomed", 320, 711),
        ]

        for vp_name, width, height in viewports:
            with open_browser_page(
                self._browser,
                self,
                viewport={"width": width, "height": height},
            ) as (_ctx, page):
                page.route("https://challenges.cloudflare.com/**", lambda route: route.abort())
                for path in routes:
                    resp = page.goto(f"{self.live_server_url}{path}", wait_until="domcontentloaded")
                    self.assertEqual(resp.status, 200, f"{path} failed at {vp_name}")
                    dims = page.evaluate(
                        "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
                    )
                    self.assertLessEqual(
                        dims["sw"],
                        dims["cw"],
                        f"Horizontal overflow on {path} at {vp_name}: {dims}",
                    )
                    if width <= 640:
                        min_font = page.evaluate(
                            """() => {
                                const els = [...document.querySelectorAll('input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"])')];
                                return els.length ? Math.min(...els.map(e => parseFloat(getComputedStyle(e).fontSize))) : 16;
                            }"""
                        )
                        self.assertGreaterEqual(min_font, 16.0, f"Input font < 16px on {path} at {vp_name}")

                    # Verify expiry / error / timeout / retry callback feedback while on /login/
                    if path == "/login/":
                        page.evaluate("() => window.rpTurnstileOnExpired && window.rpTurnstileOnExpired()")
                        self.assertTrue(page.locator(".rp-turnstile-status").first.is_visible())
                        page.locator(".rp-turnstile-retry").first.click()
                        self.assertFalse(page.locator(".rp-turnstile-status").first.is_visible())
                        page.evaluate("() => window.rpTurnstileOnError && window.rpTurnstileOnError()")
                        self.assertTrue(page.locator(".rp-turnstile-status").first.is_visible())
                        page.evaluate("() => window.rpTurnstileOnTimeout && window.rpTurnstileOnTimeout()")
                        self.assertTrue(page.locator(".rp-turnstile-status").first.is_visible())
                        page.evaluate("() => window.rpTurnstileOnSuccess && window.rpTurnstileOnSuccess('tok')")
                        self.assertFalse(page.locator(".rp-turnstile-status").first.is_visible())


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
