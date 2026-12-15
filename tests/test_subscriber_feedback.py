import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inventory.admin import SubscriberFeedbackAdmin, manager_admin_site
from inventory.models import (
    FeedbackCategory,
    FeedbackStatus,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    SubscriberFeedback,
    UserProfile,
    get_default_organization,
)
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER
from inventory.services.entitlements_service import get_or_create_subscription
from inventory.services.feedback_service import (
    FEEDBACK_MAX_LENGTH,
    FEEDBACK_RATE_LIMIT,
    build_whatsapp_url,
    resolve_owner_contact,
    resolve_owner_contacts_map,
    sanitize_page_url,
    sanitize_viewport,
)

User = get_user_model()


class SubscriberFeedbackServiceUnitTests(TestCase):
    def test_sanitize_page_url_accepts_relative_and_rejects_unsafe_schemes(self):
        self.assertEqual(sanitize_page_url("/intake/?step=2"), "/intake/?step=2")
        self.assertEqual(
            sanitize_page_url("", referer="https://rapidopack.es/dashboard/?status=draft"),
            "/dashboard/?status=draft",
        )
        self.assertEqual(sanitize_page_url("javascript:alert(1)"), "")
        self.assertEqual(sanitize_page_url("data:text/html,<script>"), "")
        self.assertEqual(sanitize_page_url("//evil.example.com/phish"), "")
        self.assertEqual(sanitize_page_url("https://external.example.com/foo"), "")
        self.assertEqual(sanitize_page_url("/intake/\r\nInjected: bad"), "/intake/Injected: bad")

    def test_sanitize_viewport_accepts_valid_and_rejects_malformed(self):
        self.assertEqual(sanitize_viewport("360x800"), "360x800")
        self.assertEqual(sanitize_viewport(" 320X711 "), "320x711")
        self.assertEqual(sanitize_viewport("1440x900"), "1440x900")
        self.assertEqual(sanitize_viewport("invalid"), "")
        self.assertEqual(sanitize_viewport("360x800;alert(1)"), "")

    def test_build_whatsapp_url_validates_digit_length(self):
        self.assertEqual(build_whatsapp_url("+34 612-345-678"), "https://wa.me/34612345678")
        self.assertEqual(build_whatsapp_url("12345"), "")
        self.assertEqual(build_whatsapp_url(""), "")


@override_settings(
    ROOT_URLCONF="config.urls_saas",
    IS_SAAS_MODE=True,
    APP_MODE="saas",
    SAAS_SUPPORT_EMAIL="soporte@rapidopack.es",
    DEFAULT_FROM_EMAIL="Rápido Pack <no-reply@rapidopack.es>",
)
class SubscriberFeedbackIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)
        cls.assistant_group, _ = Group.objects.get_or_create(name=ROLE_ASSISTANT)

        cls.default_org = get_default_organization()
        cls.superadmin = User.objects.create_superuser(
            username="fb_super@example.com",
            email="fb_super@example.com",
            password="SuperStrong!123",
            first_name="Platform Admin",
        )
        cls.superadmin.groups.add(cls.manager_group)
        OrganizationMembership.objects.get_or_create(
            organization=cls.default_org,
            user=cls.superadmin,
            defaults={"role": OrganizationRole.OWNER, "is_active": True},
        )

        cls.owner = User.objects.create_user(
            username="fb_owner@shop.es",
            email="fb_owner@shop.es",
            password="OwnerPass!123",
            first_name="Lucia",
            last_name="Gomez",
        )
        cls.owner.groups.add(cls.manager_group)
        UserProfile.objects.create(user=cls.owner, phone="+34 600 111 222")
        cls.org = Organization.objects.create(
            name="Bazar Central",
            slug="bazar-central-fb",
            owner=cls.owner,
        )
        OrganizationMembership.objects.create(
            organization=cls.org,
            user=cls.owner,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        get_or_create_subscription(cls.org)

        cls.assistant = User.objects.create_user(
            username="fb_assistant@shop.es",
            email="fb_assistant@shop.es",
            password="AssistPass!123",
            first_name="Carlos",
        )
        cls.assistant.groups.add(cls.assistant_group)
        UserProfile.objects.create(user=cls.assistant, phone="+34 699 888 777")
        OrganizationMembership.objects.create(
            organization=cls.org,
            user=cls.assistant,
            role=OrganizationRole.ASSISTANT,
            is_active=True,
        )

    def setUp(self):
        cache.clear()
        mail.outbox.clear()

    def test_submit_requires_login(self):
        resp = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps({"category": "bug", "message": "Login redirect test message."}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp["Location"])

    @override_settings(ROOT_URLCONF="config.urls", IS_SAAS_MODE=False, APP_MODE="storefront")
    def test_submit_returns_404_and_ui_hidden_when_storefront_mode(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps({"category": "bug", "message": "Should be disabled in storefront mode."}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(SubscriberFeedback.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

        dash_resp = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertNotContains(dash_resp, 'id="subscriberFeedbackModal"')
        self.assertNotContains(dash_resp, 'id="nav-feedback-btn"')
        self.assertNotContains(dash_resp, 'id="mobile-top-feedback-btn"')
        self.assertNotContains(dash_resp, 'id="mobile-link-feedback"')
        self.assertNotContains(dash_resp, 'id="footer-feedback-btn"')

    def test_ui_triggers_and_modal_render_in_saas_mode_for_owner_and_assistant(self):
        for user in (self.owner, self.assistant):
            self.client.force_login(user)
            resp = self.client.get(reverse("inventory:intake"), HTTP_ACCEPT_LANGUAGE="en")
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'id="subscriberFeedbackModal"')
            self.assertContains(resp, 'id="nav-feedback-btn"')
            self.assertContains(resp, 'id="mobile-top-feedback-btn"')
            self.assertContains(resp, 'id="mobile-link-feedback"')
            self.assertContains(resp, 'id="footer-feedback-btn"')
            self.assertContains(resp, "Feedback")

        self.client.cookies["django_language"] = "es"
        es_resp = self.client.get(reverse("inventory:dashboard"), HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(es_resp, "Comentarios")

    def test_owner_submission_persists_server_context_and_emails_support_with_reply_to(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps(
                {
                    "category": FeedbackCategory.FRICTION,
                    "message": "Saving a product on mobile takes too many taps.",
                    "page_url": "/intake/?step=photos",
                    "viewport": "360x800",
                    "user_role": "superadmin",  # must be ignored server-side
                    "plan_code": "unlimited",  # must be ignored server-side
                }
            ),
            content_type="application/json",
            HTTP_USER_AGENT="Mozilla/5.0 OPPO A74 Test",
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertTrue(data["ok"])

        fb = SubscriberFeedback.objects.get(pk=data["id"])
        self.assertEqual(fb.organization, self.org)
        self.assertEqual(fb.user, self.owner)
        self.assertEqual(fb.category, FeedbackCategory.FRICTION)
        self.assertEqual(fb.status, FeedbackStatus.OPEN)
        self.assertEqual(fb.user_role, OrganizationRole.OWNER)
        self.assertEqual(fb.plan_code, "basic")
        self.assertEqual(fb.page_url, "/intake/?step=photos")
        self.assertEqual(fb.viewport, "360x800")
        self.assertEqual(fb.submitter_email, "fb_owner@shop.es")
        self.assertEqual(fb.submitter_phone, "+34 600 111 222")
        self.assertTrue(fb.email_sent)

        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, ["soporte@rapidopack.es"])
        self.assertEqual(sent.reply_to, ["fb_owner@shop.es"])
        self.assertIn("https://wa.me/34600111222", sent.body)
        self.assertIn("/intake/?step=photos", sent.body)
        self.assertNotIn("Workspace Owner Fallback", sent.body)

    def test_assistant_submission_includes_owner_fallback_in_email(self):
        self.assertIsNone(resolve_owner_contact(self.org, exclude_user_id=self.owner.pk))
        fallback = resolve_owner_contact(self.org, exclude_user_id=self.assistant.pk)
        self.assertIsNotNone(fallback)
        self.assertEqual(fallback["email"], "fb_owner@shop.es")

        self.client.force_login(self.assistant)
        resp = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps(
                {
                    "category": FeedbackCategory.BUG,
                    "message": "Camera preview stayed blank after rotating photo.",
                    "page_url": "/intake/",
                    "viewport": "320x711",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        fb = SubscriberFeedback.objects.get(pk=resp.json()["id"])
        self.assertEqual(fb.user_role, OrganizationRole.ASSISTANT)
        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.reply_to, ["fb_assistant@shop.es"])
        self.assertIn("Workspace Owner Fallback:", sent.body)
        self.assertIn("fb_owner@shop.es", sent.body)
        self.assertIn("https://wa.me/34600111222", sent.body)

    def test_db_first_persistence_survives_smtp_failure(self):
        self.client.force_login(self.owner)
        with (
            self.assertLogs("inventory.services.feedback_service", level="ERROR") as log_ctx,
            patch("inventory.services.feedback_service.EmailMessage.send", side_effect=RuntimeError("SMTP down")),
        ):
            resp = self.client.post(
                reverse("inventory:submit_feedback"),
                data=json.dumps(
                    {
                        "category": FeedbackCategory.IDEA,
                        "message": "Add keyboard shortcut on desktop dashboard.",
                        "page_url": "/dashboard/",
                        "viewport": "1440x900",
                    }
                ),
                content_type="application/json",
            )
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(any("Failed to send subscriber feedback notification email" in entry for entry in log_ctx.output))
        fb = SubscriberFeedback.objects.get(pk=resp.json()["id"])
        self.assertFalse(fb.email_sent)
        self.assertEqual(fb.message, "Add keyboard shortcut on desktop dashboard.")

    def test_validation_and_subject_newline_injection_and_rate_limit(self):
        self.client.force_login(self.owner)

        bad_json = self.client.post(
            reverse("inventory:submit_feedback"),
            data="{not-json",
            content_type="application/json",
        )
        self.assertEqual(bad_json.status_code, 400)

        bad_cat = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps({"category": "unknown", "message": "Valid message length here."}),
            content_type="application/json",
        )
        self.assertEqual(bad_cat.status_code, 400)

        short_msg = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps({"category": "bug", "message": "hi"}),
            content_type="application/json",
        )
        self.assertEqual(short_msg.status_code, 400)

        long_msg = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps({"category": "bug", "message": "x" * (FEEDBACK_MAX_LENGTH + 1)}),
            content_type="application/json",
        )
        self.assertEqual(long_msg.status_code, 400)

        non_string_msg = self.client.post(
            reverse("inventory:submit_feedback"),
            data=json.dumps({"category": "bug", "message": 123456}),
            content_type="application/json",
        )
        self.assertEqual(non_string_msg.status_code, 400)

        # Form-encoded POST works cleanly without consuming duplicate slots
        form_resp = self.client.post(
            reverse("inventory:submit_feedback"),
            data={"category": "idea", "message": "Form-encoded feedback submission test."},
        )
        self.assertEqual(form_resp.status_code, 201)

        # Verify CR/LF in org name cannot inject email headers
        self.org.name = "Evil\r\nBcc: attacker@example.com"
        self.org.save(update_fields=["name"])
        try:
            for idx in range(FEEDBACK_RATE_LIMIT - 1):
                ok_resp = self.client.post(
                    reverse("inventory:submit_feedback"),
                    data=json.dumps(
                        {
                            "category": "bug",
                            "message": f"Valid bug report number {idx} from user.",
                        }
                    ),
                    content_type="application/json",
                )
                self.assertEqual(ok_resp.status_code, 201)
            self.assertNotIn("\r", mail.outbox[0].subject)
            self.assertNotIn("\n", mail.outbox[0].subject)

            # 6th request inside 15-minute window is rate limited
            limited = self.client.post(
                reverse("inventory:submit_feedback"),
                data=json.dumps({"category": "bug", "message": "Sixth bug report should be rate limited."}),
                content_type="application/json",
            )
            self.assertEqual(limited.status_code, 429)
        finally:
            self.org.name = "Bazar Central"
            self.org.save(update_fields=["name"])

    def test_platform_admin_feedback_triage_rbac_filtering_update_and_bulk_queries(self):
        fb_open = SubscriberFeedback.objects.create(
            organization=self.org,
            user=self.assistant,
            category=FeedbackCategory.BUG,
            message="Assistant bug waiting for triage.",
            status=FeedbackStatus.OPEN,
            page_url="/intake/",
            plan_code="free-trial",
            user_role=OrganizationRole.ASSISTANT,
            viewport="360x800",
            submitter_email=self.assistant.email,
            submitter_phone="+34 699 888 777",
            email_sent=True,
        )

        # Non-superadmin denied
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("inventory:platform_admin_feedback_list")).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse("inventory:platform_admin_feedback_update", kwargs={"feedback_id": fb_open.pk}),
                {"action": "resolve"},
            ).status_code,
            403,
        )

        # Superadmin sees badge on /platform-admin/ and triage list
        self.client.force_login(self.superadmin)
        dash_resp = self.client.get(reverse("inventory:platform_admin_dashboard"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'id="platformOpenFeedbackBadge"')

        list_resp = self.client.get(reverse("inventory:platform_admin_feedback_list"))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, "Assistant bug waiting for triage.")
        self.assertContains(list_resp, "https://wa.me/34699888777")
        self.assertContains(list_resp, "Owner fallback:")
        self.assertContains(list_resp, "fb_owner@shop.es")

        # Verify bounded query count (no N+1 across multiple distinct organizations)
        with CaptureQueriesContext(connection) as ctx_small:
            self.client.get(reverse("inventory:platform_admin_feedback_list"))
        small_queries = len(ctx_small)

        for i in range(4):
            extra_owner = User.objects.create_user(
                username=f"extra_owner_{i}@shop.es",
                email=f"extra_owner_{i}@shop.es",
                password="Pass!1234",
            )
            extra_org = Organization.objects.create(
                name=f"Extra Org {i}",
                slug=f"extra-org-fb-{i}",
                owner=extra_owner,
            )
            OrganizationMembership.objects.create(
                organization=extra_org,
                user=extra_owner,
                role=OrganizationRole.OWNER,
                is_active=True,
            )
            SubscriberFeedback.objects.create(
                organization=extra_org,
                user=extra_owner,
                category=FeedbackCategory.IDEA,
                message=f"Bulk query test feedback {i}",
                status=FeedbackStatus.OPEN,
            )

        with CaptureQueriesContext(connection) as ctx_large:
            self.client.get(reverse("inventory:platform_admin_feedback_list"))
        self.assertEqual(len(ctx_large), small_queries)

        # Resolve with notes & safe redirect preservation
        update_url = reverse("inventory:platform_admin_feedback_update", kwargs={"feedback_id": fb_open.pk})
        resolve_resp = self.client.post(
            update_url,
            {
                "action": "resolve",
                "admin_notes": "Fixed camera rotation handler in commit abc1234.",
                "status_filter": "open",
                "category_filter": "bug",
            },
        )
        self.assertEqual(resolve_resp.status_code, 302)
        self.assertTrue(resolve_resp["Location"].endswith("/platform-admin/feedback/?status=open&category=bug"))

        fb_open.refresh_from_db()
        self.assertEqual(fb_open.status, FeedbackStatus.RESOLVED)
        self.assertEqual(fb_open.admin_notes, "Fixed camera rotation handler in commit abc1234.")
        resolved_ts = fb_open.resolved_at
        self.assertIsNotNone(resolved_ts)
        self.assertEqual(fb_open.resolved_by, self.superadmin)

        # action="save" on a resolved item updates notes without clearing resolved_at/resolved_by
        save_resp = self.client.post(
            update_url,
            {
                "action": "save",
                "admin_notes": "Updated note while still resolved.",
                "status_filter": "resolved",
                "category_filter": "bug",
            },
        )
        self.assertEqual(save_resp.status_code, 302)
        self.assertTrue(save_resp["Location"].endswith("/platform-admin/feedback/?status=resolved&category=bug"))
        fb_open.refresh_from_db()
        self.assertEqual(fb_open.status, FeedbackStatus.RESOLVED)
        self.assertEqual(fb_open.admin_notes, "Updated note while still resolved.")
        self.assertEqual(fb_open.resolved_at, resolved_ts)
        self.assertEqual(fb_open.resolved_by, self.superadmin)

        # Status/category filtering & invalid filter fallback
        resolved_list = self.client.get(reverse("inventory:platform_admin_feedback_list") + "?status=resolved&category=bug")
        self.assertEqual(resolved_list.status_code, 200)
        self.assertContains(resolved_list, "Assistant bug waiting for triage.")

        bogus_filter = self.client.get(reverse("inventory:platform_admin_feedback_list") + "?status=bogus&category=bogus")
        self.assertEqual(bogus_filter.status_code, 200)
        self.assertEqual(bogus_filter.context["status_filter"], FeedbackStatus.OPEN)
        self.assertEqual(bogus_filter.context["category_filter"], "all")

        # Reopen clears resolution audit fields
        reopen_resp = self.client.post(
            update_url,
            {
                "action": "reopen",
                "admin_notes": "Re-checking on OPPO A74.",
                "status_filter": "all",
                "category_filter": "all",
            },
        )
        self.assertEqual(reopen_resp.status_code, 302)
        fb_open.refresh_from_db()
        self.assertEqual(fb_open.status, FeedbackStatus.OPEN)
        self.assertIsNone(fb_open.resolved_at)
        self.assertIsNone(fb_open.resolved_by)

    def test_legacy_org_owner_fallback_and_admin_save_model(self):
        legacy_owner = User.objects.create_user(
            username="legacy_owner@shop.es",
            email="legacy_owner@shop.es",
            password="Pass!1234",
            first_name="Legacy Owner",
        )
        UserProfile.objects.create(user=legacy_owner, phone="+34 611 222 333")
        legacy_org = Organization.objects.create(
            name="Legacy No-Membership Shop",
            slug="legacy-no-membership-shop",
            owner=legacy_owner,
        )
        legacy_assistant = User.objects.create_user(
            username="legacy_assistant@shop.es",
            email="legacy_assistant@shop.es",
            password="Pass!1234",
        )
        OrganizationMembership.objects.create(
            organization=legacy_org,
            user=legacy_assistant,
            role=OrganizationRole.ASSISTANT,
            is_active=True,
        )

        # Both single and bulk helpers fall back to Organization.owner when no OWNER membership row exists
        contact = resolve_owner_contact(legacy_org, exclude_user_id=legacy_assistant.pk)
        self.assertIsNotNone(contact)
        self.assertEqual(contact["email"], "legacy_owner@shop.es")
        self.assertEqual(contact["whatsapp_url"], "https://wa.me/34611222333")
        bulk_map = resolve_owner_contacts_map([legacy_org.pk])
        self.assertEqual(bulk_map[legacy_org.pk]["email"], "legacy_owner@shop.es")

        # Django Admin save_model sets/clears resolved_at and resolved_by
        fb = SubscriberFeedback.objects.create(
            organization=legacy_org,
            user=legacy_assistant,
            category=FeedbackCategory.BUG,
            message="Legacy org admin save_model test.",
        )
        admin_instance = manager_admin_site._registry[SubscriberFeedback]
        request_mock = RequestFactory().post("/admin/inventory/subscriberfeedback/")
        request_mock.user = self.superadmin

        fb.status = FeedbackStatus.RESOLVED
        admin_instance.save_model(request_mock, fb, form=None, change=True)
        fb.refresh_from_db()
        self.assertIsNotNone(fb.resolved_at)
        self.assertEqual(fb.resolved_by, self.superadmin)

        fb.status = FeedbackStatus.OPEN
        admin_instance.save_model(request_mock, fb, form=None, change=True)
        fb.refresh_from_db()
        self.assertIsNone(fb.resolved_at)
        self.assertIsNone(fb.resolved_by)

    def test_spanish_locale_rendering_and_django_admin_registration(self):
        self.assertIn(SubscriberFeedback, manager_admin_site._registry)
        self.assertIsInstance(manager_admin_site._registry[SubscriberFeedback], SubscriberFeedbackAdmin)

        self.client.force_login(self.superadmin)
        resp = self.client.get(
            reverse("inventory:platform_admin_feedback_list"),
            HTTP_ACCEPT_LANGUAGE="es",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Comentarios de suscriptores")

        intake_resp = self.client.get(
            reverse("inventory:intake"),
            HTTP_ACCEPT_LANGUAGE="es",
        )
        self.assertContains(intake_resp, "Enviar comentario")
