"""
Playwright Mobile Overflow Audit across SaaS Public, Auth, and Core Workspace Routes.

Checks `document.documentElement.scrollWidth <= document.documentElement.clientWidth`
at 390x844, 360x800 (OPPO A74), and 320x711 (OPPO A74 zoomed/low-DPI) in both ES and EN.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.urls import reverse

from inventory.models import (
    Category,
    ClarificationStatus,
    ComplianceVerdict,
    FeedbackCategory,
    FeedbackStatus,
    MarketplaceSite,
    Organization,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Pallet,
    Product,
    ProductClarification,
    ProductCondition,
    ProductListingLink,
    ProductStatus,
    ProductStatusLog,
    Provider,
    ProviderType,
    PushSubscription,
    SubscriberFeedback,
)
from inventory.services.entitlements_service import get_or_create_subscription
from tests.helpers import (
    goto_authenticated,
    login_in_browser,
    open_browser_page,
    start_shared_browser,
)

User = get_user_model()

MOBILE_VIEWPORTS = (
    ("390x844", 390, 844),
    ("360x800", 360, 800),
    ("320x711", 320, 711),
)

_OVERFLOW_INSPECT_JS = """() => {
    const docEl = document.documentElement;
    const cw = docEl.clientWidth;
    const sw = docEl.scrollWidth;
    const offenders = [];
    for (const el of document.querySelectorAll('body *')) {
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden') continue;
        if (el.classList.contains('sr-only')) continue;
        const rect = el.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) continue;
        const isScrollRail = (
            style.overflowX === 'auto' || style.overflowX === 'scroll'
            || el.closest('.overflow-x-auto') !== null
        );
        if (!isScrollRail && (rect.right > cw + 1 || rect.left < -1)) {
            offenders.push({
                kind: 'viewport_clip',
                tag: el.tagName.toLowerCase(),
                id: el.id || '',
                cls: typeof el.className === 'string' ? el.className.slice(0, 100) : '',
                left: Math.round(rect.left),
                right: Math.round(rect.right),
                cw: cw,
                text: (el.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 50),
            });
            if (offenders.length >= 10) break;
        }
        const isTruncated = style.textOverflow === 'ellipsis' || el.classList.contains('truncate');
        if (
            style.overflowX === 'hidden'
            && !isTruncated
            && el.clientWidth > 0
            && el.scrollWidth > el.clientWidth + 2
        ) {
            offenders.push({
                kind: 'internal_clip',
                tag: el.tagName.toLowerCase(),
                id: el.id || '',
                cls: typeof el.className === 'string' ? el.className.slice(0, 100) : '',
                clientW: el.clientWidth,
                scrollW: el.scrollWidth,
                text: (el.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 50),
            });
            if (offenders.length >= 10) break;
        }
    }
    const ok = sw <= cw && offenders.length === 0;
    return { ok, clientWidth: cw, scrollWidth: sw, offenders };
}"""


@override_settings(
    ROOT_URLCONF="config.urls_saas",
    IS_SAAS_MODE=True,
    APP_MODE="saas",
    TURNSTILE_ENABLED=False,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class MobileOverflowAuditTests(StaticLiveServerTestCase):
    """Verify zero horizontal overflow across SaaS, auth, and workspace routes on narrow mobile."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._browser = start_shared_browser(cls)

    def setUp(self):
        manager_group, _ = Group.objects.get_or_create(name="managers")
        self.owner = User.objects.create_user(
            username="mobile_owner@example.com",
            email="mobile_owner@example.com",
            password="password123",
            first_name="Lucia Gomez",
            is_staff=True,
        )
        self.owner.groups.add(manager_group)
        self.org = Organization.objects.create(
            name="Tienda Movil Valencia",
            slug="tienda-movil-valencia",
            owner=self.owner,
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        get_or_create_subscription(self.org)
        OrganizationFeatureOverride.objects.update_or_create(
            organization=self.org,
            defaults={
                "feature_flags_override": {
                    "ai_pricing": True,
                    "ai_web_search": True,
                    "ai_policy_analyzer": True,
                    "initial_policy_check": True,
                    "product_audit_log": True,
                    "inventory_pallets": True,
                    "marketplace_sync": True,
                    "team_assistants": True,
                    "push_notifications": True,
                }
            },
        )
        self.category, _ = Category.objects.get_or_create(
            slug="electronica-test",
            defaults={"name": "Electronica"},
        )
        self.provider = Provider.objects.create(
            organization=self.org,
            name="Proveedor Mayorista Norte S.L.",
            provider_type=ProviderType.WHOLESALER,
        )
        self.pallet = Pallet.objects.create(
            organization=self.org,
            number=14,
            provider=self.provider,
            purchase_price=Decimal("250.00"),
        )
        self.site, _ = MarketplaceSite.objects.get_or_create(
            slug="wallapop",
            defaults={"name": "Wallapop", "order": 1, "is_active": True},
        )
        self.product = Product.objects.create(
            organization=self.org,
            created_by=self.owner,
            pallet=self.pallet,
            provider=self.provider,
            acquisition_cost=Decimal("24.00"),
            category=self.category,
            condition=ProductCondition.VERY_GOOD,
            ai_title="Taladro Percutor Profesional Bosch GSB 13 RE con Maletin",
            ai_description="Taladro en perfecto estado con maletin original y accesorios.",
            raw_note="bosch gsb 13 funciona perfecto con maletin",
            sale_price=Decimal("55.00"),
            status=ProductStatus.PUBLISHED,
            compliance_status=ComplianceVerdict.APPROVED,
        )
        ProductListingLink.objects.create(
            product=self.product,
            site=self.site,
            url=f"https://es.wallapop.com/item/bosch-{self.product.pk}",
            is_active=True,
        )
        long_staff = User.objects.create_user(
            username="very.long.email.address.mobile.audit.staff@subdomain.company-example.es",
            email="very.long.email.address.mobile.audit.staff@subdomain.company-example.es",
            password="password123",
            is_staff=True,
        )
        ProductStatusLog.objects.create(
            organization=self.org,
            product=self.product,
            from_status=ProductStatus.READY,
            to_status=ProductStatus.PUBLISHED,
            changed_by=long_staff,
            trigger="manual_edit",
        )

        self.superadmin = User.objects.create_superuser(
            username="mobile_super@example.com",
            email="mobile_super@example.com",
            password="password123",
            first_name="Super Admin",
        )
        self.superadmin.groups.add(manager_group)
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.superadmin,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        SubscriberFeedback.objects.create(
            organization=self.org,
            user=long_staff,
            category=FeedbackCategory.BUG,
            message="Camera preview froze on OPPO A74 after rotating image in mobile intake.",
            status=FeedbackStatus.OPEN,
            page_url="/intake/?status=awaiting_info&filter=very_long_query_parameter_value",
            plan_code="free-trial",
            user_role=OrganizationRole.ASSISTANT,
            viewport="320x711",
            build_commit="e3fc298",
            submitter_email=long_staff.email,
            submitter_phone="+34 699 888 777",
            email_sent=True,
        )

    def _assert_routes_no_overflow(self, page, routes, lang_code):
        failures = []
        for label, path in routes:
            url = f"{self.live_server_url}{path}"
            if path.startswith(("/dashboard", "/intake", "/products", "/pallets", "/account", "/platform-admin")):
                goto_authenticated(page, url)
            else:
                resp = page.goto(url, wait_until="domcontentloaded")
                self.assertIsNotNone(resp, f"No response for {path}")
                self.assertEqual(resp.status, 200, f"GET {path} returned {resp.status}")

            for vp_name, width, height in MOBILE_VIEWPORTS:
                page.set_viewport_size({"width": width, "height": height})
                page.wait_for_timeout(80)
                result = page.evaluate(_OVERFLOW_INSPECT_JS)
                if not result["ok"]:
                    failures.append(
                        f"[{lang_code}] {label} ({path}) @ {vp_name}: "
                        f"scrollWidth={result['scrollWidth']} > clientWidth={result['clientWidth']} "
                        f"offenders={result['offenders']}"
                    )
        self.assertEqual(failures, [], "\n".join(failures))

    def test_public_saas_and_auth_pages_mobile_overflow(self):
        public_routes = [
            ("landing", reverse("saas_landing")),
            ("register", reverse("inventory:register")),
            ("login", reverse("inventory:login")),
            ("verify_email_pending", reverse("inventory:verify_email_pending")),
            ("password_reset", reverse("inventory:password_reset")),
            ("password_reset_done", reverse("inventory:password_reset_done")),
            ("privacy", reverse("saas_privacy")),
            ("terms", reverse("saas_terms")),
        ]
        for lang_code, accept_header in (("es", "es-ES,es;q=0.9"), ("en", "en-US,en;q=0.9")):
            with open_browser_page(
                self._browser,
                self,
                viewport={"width": 390, "height": 844},
                extra_http_headers={"Accept-Language": accept_header},
                failure_name=f"mobile_overflow_public_{lang_code}",
            ) as (_context, page):
                self._assert_routes_no_overflow(page, public_routes, lang_code)
                page.goto(f"{self.live_server_url}{reverse('saas_landing')}", wait_until="domcontentloaded")
                for removed_id in ("#landingSectionNav", "#heroTabInventory", "#heroPhoneMockup", "#volumeGrowthSection", "#preguntas", "#registro"):
                    self.assertEqual(
                        page.locator(removed_id).count(),
                        0,
                        f"[{lang_code}] Retired {removed_id} must not render",
                    )
                for vp_label, vp_width, vp_height in (
                    ("768x1024", 768, 1024),
                    ("1024x900", 1024, 900),
                    ("1440x900", 1440, 900),
                ):
                    page.set_viewport_size({"width": vp_width, "height": vp_height})
                    page.wait_for_timeout(50)
                    horiz_metrics = page.evaluate("""() => {
                        const card = document.querySelector('#basicPlanCard');
                        const summary = document.querySelector('#basicPlanSummary')?.getBoundingClientRect();
                        const features = document.querySelector('#basicPlanFeatures')?.getBoundingClientRect();
                        const ulCols = document.querySelectorAll('#basicPlanFeatures ul li');
                        return {
                            cardVisible: Boolean(card),
                            summaryRight: summary ? summary.right : null,
                            featuresLeft: features ? features.left : null,
                            summaryTop: summary ? summary.top : null,
                            featuresTop: features ? features.top : null,
                            featureCount: ulCols.length,
                            colCount: new Set(Array.from(ulCols).map((el) => Math.round(el.getBoundingClientRect().left))).size,
                        };
                    }""")
                    self.assertTrue(horiz_metrics["cardVisible"], f"[{lang_code}] Missing #basicPlanCard @ {vp_label}")
                    self.assertEqual(horiz_metrics["featureCount"], 5, f"[{lang_code}] Expected 5 features @ {vp_label}")
                    self.assertEqual(horiz_metrics["colCount"], 2, f"[{lang_code}] Expected 2 feature columns @ {vp_label}: {horiz_metrics}")
                    self.assertGreaterEqual(
                        horiz_metrics["featuresLeft"],
                        horiz_metrics["summaryRight"] - 2.0,
                        f"[{lang_code}] #basicPlanCard should lay out horizontally @ {vp_label}: {horiz_metrics}",
                    )
                # Exercise long-email branch on /verify-email/pending/ at 320x711
                page.goto(f"{self.live_server_url}{reverse('inventory:register')}", wait_until="domcontentloaded")
                page.locator("#id_full_name").fill("Mobile Audit Tester")
                page.locator("#id_email").fill(f"very.long.email.address.mobile.audit.{lang_code}@subdomain.company-example.es")
                page.locator("#id_password").fill("Str0ng!Password99")
                page.locator("#registerSubmitBtn").click()
                page.wait_for_url("**/verify-email/pending/**", wait_until="domcontentloaded", timeout=10000)
                page.set_viewport_size({"width": 320, "height": 711})
                page.wait_for_timeout(50)
                pending_res = page.evaluate(_OVERFLOW_INSPECT_JS)
                self.assertTrue(pending_res["ok"], f"[{lang_code}] verify_email_pending (long email) @ 320x711 overflow: {pending_res}")

    def test_authenticated_workspace_pages_mobile_overflow(self):
        from inventory.models import Plan

        sample_plan = Plan.objects.order_by("id").first()
        owner_routes = [
            ("dashboard", reverse("inventory:dashboard")),
            ("intake", reverse("inventory:intake")),
            ("product_detail", reverse("inventory:product_detail", kwargs={"pk": self.product.pk})),
            ("pallets", reverse("inventory:pallets")),
            ("pallet_edit", reverse("inventory:pallet_edit", kwargs={"pk": self.pallet.pk})),
            ("provider_edit", reverse("inventory:provider_edit", kwargs={"pk": self.provider.pk})),
            ("account", reverse("inventory:account_dashboard")),
        ]
        superadmin_routes = [
            ("platform_admin", reverse("inventory:platform_admin_dashboard")),
            ("platform_admin_feedback", reverse("inventory:platform_admin_feedback_list")),
            ("platform_admin_org_detail", reverse("inventory:platform_admin_org_detail", kwargs={"org_id": self.org.pk})),
            ("platform_admin_plans", reverse("inventory:platform_admin_plans")),
            ("platform_admin_plan_create", reverse("inventory:platform_admin_plan_create")),
        ]
        if sample_plan is not None:
            superadmin_routes.append(
                ("platform_admin_plan_edit", reverse("inventory:platform_admin_plan_edit", kwargs={"plan_id": sample_plan.pk}))
            )
        for lang_code, accept_header in (("es", "es-ES,es;q=0.9"), ("en", "en-US,en;q=0.9")):
            with open_browser_page(
                self._browser,
                self,
                viewport={"width": 390, "height": 844},
                extra_http_headers={"Accept-Language": accept_header},
                failure_name=f"mobile_overflow_owner_{lang_code}",
            ) as (_context, page):
                login_in_browser(page, self.live_server_url, "mobile_owner@example.com")
                self._assert_routes_no_overflow(page, owner_routes, lang_code)
                self.assertTrue(
                    page.locator("#accountAiCapacityCard").is_visible(),
                    f"[{lang_code}] #accountAiCapacityCard should be visible on /account/",
                )
                goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:dashboard')}")
                self.assertTrue(
                    page.locator("#dashboardPlanQuotaBar").is_visible(),
                    f"[{lang_code}] #dashboardPlanQuotaBar should be visible on /dashboard/",
                )
                for removed_id in ("#navAiCapacityAlert", "#navProductQuotaPill", "#mobileDrawerAiGauge"):
                    self.assertEqual(
                        page.locator(removed_id).count(),
                        0,
                        f"[{lang_code}] Removed navbar pill {removed_id} must not render",
                    )
                goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:intake')}")
                self.assertEqual(
                    page.locator("#intakePlanQuotaBar").count(),
                    0,
                    f"[{lang_code}] #intakePlanQuotaBar must stay hidden below 67% usage",
                )
                # Also verify product_detail tabs, >= 67% threshold quota banner & mobile menu drawer at 320x711
                sub = get_or_create_subscription(self.org)
                sub.ai_credits_balance = 15
                sub.save(update_fields=["ai_credits_balance"])
                try:
                    goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:intake')}")
                    self.assertTrue(
                        page.locator("#intakePlanQuotaBar").is_visible(),
                        f"[{lang_code}] #intakePlanQuotaBar must render on /intake/ when usage >= 67%",
                    )
                    page.set_viewport_size({"width": 320, "height": 711})
                    page.wait_for_timeout(50)
                    intake_low_res = page.evaluate(_OVERFLOW_INSPECT_JS)
                    self.assertTrue(
                        intake_low_res["ok"],
                        f"[{lang_code}] intake low capacity @ 320x711 overflow: {intake_low_res}",
                    )
                    goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:dashboard')}")
                    page.set_viewport_size({"width": 320, "height": 711})
                    page.wait_for_timeout(50)
                    low_res = page.evaluate(_OVERFLOW_INSPECT_JS)
                    self.assertTrue(low_res["ok"], f"[{lang_code}] dashboard low capacity @ 320x711 overflow: {low_res}")
                    menu_btn = page.locator("#mobile-menu-button")
                    if menu_btn.count() > 0 and menu_btn.is_visible():
                        menu_btn.click()
                        page.wait_for_timeout(50)
                        res = page.evaluate(_OVERFLOW_INSPECT_JS)
                        self.assertTrue(res["ok"], f"[{lang_code}] dashboard #mobile-menu open @ 320x711 overflow: {res}")
                finally:
                    sub.ai_credits_balance = 100
                    sub.save(update_fields=["ai_credits_balance"])

                goto_authenticated(page, f"{self.live_server_url}{reverse('inventory:product_detail', kwargs={'pk': self.product.pk})}")
                page.set_viewport_size({"width": 320, "height": 711})
                for tab_id in (
                    "#tabBtnWorkspaceChannels",
                    "#tabBtnWorkspaceNotes",
                    "#tabBtnWorkspaceCompliance",
                ):
                    tab = page.locator(tab_id)
                    self.assertEqual(tab.count(), 1, f"[{lang_code}] Missing expected tab button {tab_id}")
                    tab.click()
                    page.wait_for_timeout(50)
                    res = page.evaluate(_OVERFLOW_INSPECT_JS)
                    self.assertTrue(res["ok"], f"[{lang_code}] product_detail {tab_id} @ 320x711 overflow: {res}")
                risk_score = page.locator("#clauseGuardRiskScore")
                self.assertTrue(risk_score.is_visible(), f"[{lang_code}] #clauseGuardRiskScore must be visible")
                risk_box = risk_score.bounding_box()
                self.assertIsNotNone(risk_box)
                self.assertLessEqual(
                    risk_box["x"] + risk_box["width"],
                    320.5,
                    f"[{lang_code}] #clauseGuardRiskScore clipped past 320px: {risk_box}",
                )
                history_summary = page.locator("#status-history-card")
                self.assertEqual(history_summary.count(), 1, f"[{lang_code}] Missing #status-history-card")
                history_summary.click()
                page.wait_for_timeout(50)
                self.assertTrue(
                    page.locator("#status-history-section").is_visible(),
                    f"[{lang_code}] #status-history-section should be visible after expanding disclosure",
                )
                history_res = page.evaluate(_OVERFLOW_INSPECT_JS)
                self.assertTrue(
                    history_res["ok"],
                    f"[{lang_code}] product_detail #status-history-section expanded @ 320x711 overflow: {history_res}",
                )

            with open_browser_page(
                self._browser,
                self,
                viewport={"width": 390, "height": 844},
                extra_http_headers={"Accept-Language": accept_header},
                failure_name=f"mobile_overflow_admin_{lang_code}",
            ) as (_context, page):
                login_in_browser(page, self.live_server_url, "mobile_super@example.com")
                self._assert_routes_no_overflow(page, superadmin_routes, lang_code)

                # Desktop navbar overflow guard (worst-case superuser density: pending doubt + push + feedback + admin + platform)
                doubt_product = Product.objects.create(
                    organization=self.org,
                    created_by=self.owner,
                    category=self.category,
                    ai_title="Taladro prueba nav desktop",
                    raw_note="taladro desktop",
                    status=ProductStatus.AWAITING_INFO,
                )
                clarification = ProductClarification.objects.create(
                    product=doubt_product,
                    asked_by=self.owner,
                    question="¿Incluye batería?",
                    status=ClarificationStatus.PENDING,
                )
                push_sub = PushSubscription.objects.create(
                    user=self.superadmin,
                    endpoint=f"https://push.example.com/desktop-audit-{lang_code}",
                    p256dh="audit-p256dh-key",
                    auth="audit-auth-secret",
                    is_active=True,
                )
                try:
                    desktop_routes = (
                        ("dashboard", reverse("inventory:dashboard")),
                        ("platform_admin_feedback", reverse("inventory:platform_admin_feedback_list")),
                    )
                    for route_label, route_path in desktop_routes:
                        goto_authenticated(page, f"{self.live_server_url}{route_path}")
                        for vp_label, w, h in (
                            ("1024x768", 1024, 768),
                            ("1280x800", 1280, 800),
                            ("1440x900", 1440, 900),
                        ):
                            page.set_viewport_size({"width": w, "height": h})
                            page.wait_for_timeout(50)
                            res = page.evaluate(_OVERFLOW_INSPECT_JS)
                            self.assertTrue(
                                res["ok"],
                                f"[{lang_code}] {route_label} desktop navbar @ {vp_label} overflow: {res}",
                            )
                            slack_px = page.evaluate(
                                """() => {
                                    const row = document.querySelector('header .flex.justify-between');
                                    const logo = row.children[0].getBoundingClientRect();
                                    const right = row.children[1].getBoundingClientRect();
                                    return Math.round(right.left - logo.right);
                                }"""
                            )
                            self.assertGreaterEqual(
                                slack_px,
                                20,
                                f"[{lang_code}] {route_label} desktop navbar @ {vp_label} too tight ({slack_px}px slack)",
                            )
                            self.assertTrue(
                                page.locator("#badge-pending-clarifications").is_visible(),
                                f"[{lang_code}] #badge-pending-clarifications should be visible @ {vp_label}",
                            )
                            self.assertTrue(
                                page.locator("#push-toggle-btn").is_visible(),
                                f"[{lang_code}] #push-toggle-btn should be visible @ {vp_label}",
                            )
                            self.assertTrue(
                                page.locator("#push-test-btn").is_visible(),
                                f"[{lang_code}] #push-test-btn should be visible @ {vp_label}",
                            )
                            self.assertTrue(
                                page.locator("#nav-feedback-btn").is_visible(),
                                f"[{lang_code}] #nav-feedback-btn should be visible @ {vp_label}",
                            )

                    # Verify #desktop-account-menu opens cleanly, exposes links, and closes on Escape
                    account_summary = page.locator("#desktop-account-menu > summary")
                    self.assertTrue(account_summary.is_visible())
                    account_summary.click()
                    page.wait_for_timeout(50)
                    self.assertTrue(page.locator("#nav-account-link").is_visible())
                    admin_href = reverse("admin:index")
                    self.assertTrue(page.locator(f'#desktop-account-menu a[href="{admin_href}"]').is_visible())
                    self.assertTrue(page.locator('#desktop-account-menu button[type="submit"]').is_visible())
                    menu_res = page.evaluate(_OVERFLOW_INSPECT_JS)
                    self.assertTrue(
                        menu_res["ok"],
                        f"[{lang_code}] #desktop-account-menu open @ 1440x900 overflow: {menu_res}",
                    )
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(50)
                    self.assertFalse(page.locator("#nav-account-link").is_visible())
                finally:
                    push_sub.delete()
                    clarification.delete()
                    doubt_product.delete()
