import io
import json
import urllib.error
from unittest.mock import MagicMock, patch

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import RequestFactory, TestCase, override_settings

from inventory.context_processors import turnstile as turnstile_context_processor
from inventory.services.turnstile_service import (
    DUMMY_SECRET_ALWAYS_FAIL,
    DUMMY_SECRET_ALWAYS_PASS,
    verify_turnstile_token,
)


class TurnstileServiceTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_empty_or_whitespace_token_returns_false(self):
        self.assertFalse(verify_turnstile_token(""))
        self.assertFalse(verify_turnstile_token("   "))
        self.assertFalse(verify_turnstile_token(None))

    @override_settings(TURNSTILE_SECRET_KEY="")
    def test_missing_secret_key_returns_false(self):
        self.assertFalse(verify_turnstile_token("valid-looking-token"))

    @override_settings(TURNSTILE_SECRET_KEY=DUMMY_SECRET_ALWAYS_PASS)
    def test_cloudflare_dummy_always_pass_key(self):
        self.assertTrue(verify_turnstile_token("dummy-token"))

    @override_settings(TURNSTILE_SECRET_KEY=DUMMY_SECRET_ALWAYS_FAIL)
    def test_cloudflare_dummy_always_fail_key(self):
        self.assertFalse(verify_turnstile_token("dummy-token"))

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key-12345", TURNSTILE_TIMEOUT=3.0)
    @patch("urllib.request.urlopen")
    def test_successful_verification_with_mocked_http(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = json.dumps({"success": True}).encode("utf-8")
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        result = verify_turnstile_token("client-token-abc", remote_ip="192.168.1.50")
        self.assertTrue(result)

        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.full_url, "https://challenges.cloudflare.com/turnstile/v0/siteverify")
        self.assertEqual(req.get_method(), "POST")

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key-12345")
    @patch("urllib.request.urlopen")
    def test_failed_verification_returns_false(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = json.dumps({
            "success": False,
            "error-codes": ["invalid-input-response"],
        }).encode("utf-8")
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        result = verify_turnstile_token("invalid-client-token")
        self.assertFalse(result)

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key-12345")
    @patch("urllib.request.urlopen")
    def test_timeout_error_fails_closed(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("Connection timed out")
        result = verify_turnstile_token("token-under-timeout")
        self.assertFalse(result)

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key-12345")
    @patch("urllib.request.urlopen")
    def test_http_error_fails_closed(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://challenges.cloudflare.com/turnstile/v0/siteverify",
            code=500,
            msg="Internal Server Error",
            hdrs={},
            fp=io.BytesIO(b"error"),
        )
        result = verify_turnstile_token("token-under-500")
        self.assertFalse(result)

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key-12345")
    @patch("urllib.request.urlopen")
    def test_url_error_fails_closed(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.URLError("DNS resolution failed")
        result = verify_turnstile_token("token-dns-failure")
        self.assertFalse(result)

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key-12345")
    @patch("urllib.request.urlopen")
    def test_invalid_json_fails_closed(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = b"<html>Cloudflare Gateway Error</html>"
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        result = verify_turnstile_token("token-bad-json")
        self.assertFalse(result)

    @override_settings(TURNSTILE_SITE_KEY="site-key-xyz", TURNSTILE_ENABLED=True)
    def test_turnstile_context_processor_enabled(self):
        request = self.factory.get("/login/")
        context = turnstile_context_processor(request)
        self.assertEqual(context["TURNSTILE_SITE_KEY"], "site-key-xyz")
        self.assertTrue(context["TURNSTILE_ENABLED"])

    @override_settings(TURNSTILE_SITE_KEY="", TURNSTILE_ENABLED=False)
    def test_turnstile_context_processor_disabled(self):
        request = self.factory.get("/login/")
        context = turnstile_context_processor(request)
        self.assertEqual(context["TURNSTILE_SITE_KEY"], "")
        self.assertFalse(context["TURNSTILE_ENABLED"])


class PublicLoginTurnstileTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        self.user = User.objects.create_user(username="turnstile_user", password="secretpassword")

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="1x0000000000000000000000000000000AA",
    )
    def test_login_page_renders_turnstile_widget_when_enabled(self):
        response = self.client.get("/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "challenges.cloudflare.com/turnstile/v0/api.js")
        self.assertContains(response, 'class="cf-turnstile"')
        self.assertContains(response, 'data-sitekey="1x00000000000000000000AA"')
        self.assertContains(response, 'data-theme="light"')

    @override_settings(
        TURNSTILE_ENABLED=False,
        TURNSTILE_SITE_KEY="",
        TURNSTILE_SECRET_KEY="",
    )
    def test_login_page_omits_turnstile_widget_when_disabled(self):
        response = self.client.get("/login/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "challenges.cloudflare.com/turnstile/v0/api.js")
        self.assertNotContains(response, 'class="cf-turnstile"')

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="test-site-key",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_login_post_missing_token_fails_validation(self):
        response = self.client.post("/login/", {
            "username": "turnstile_user",
            "password": "secretpassword",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "Please complete the security challenge.")

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="test-site-key",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    @patch("inventory.forms.verify_turnstile_token", return_value=False)
    def test_login_post_invalid_token_fails_validation(self, mock_verify):
        response = self.client.post("/login/", {
            "username": "turnstile_user",
            "password": "secretpassword",
            "cf-turnstile-response": "invalid-token",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Security verification failed. Please try again.")
        mock_verify.assert_called_once()

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="test-site-key",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_turnstile_error_messages_in_spanish(self):
        from django.utils import translation
        with translation.override("es"):
            response = self.client.post("/login/", {
                "username": "turnstile_user",
                "password": "secretpassword",
            }, headers={"Accept-Language": "es"})
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Por favor, completa la verificación de seguridad.")


    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="test-site-key",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    @patch("inventory.forms.verify_turnstile_token", return_value=True)
    def test_login_post_valid_token_succeeds(self, mock_verify):
        response = self.client.post("/login/", {
            "username": "turnstile_user",
            "password": "secretpassword",
            "cf-turnstile-response": "valid-token-123",
        })
        # Should redirect to intake or dashboard
        self.assertEqual(response.status_code, 302)
        mock_verify.assert_called_once()

    @override_settings(
        TURNSTILE_ENABLED=False,
        TURNSTILE_SITE_KEY="",
        TURNSTILE_SECRET_KEY="",
    )
    def test_login_post_without_token_succeeds_when_disabled(self):
        response = self.client.post("/login/", {
            "username": "turnstile_user",
            "password": "secretpassword",
        })
        self.assertEqual(response.status_code, 302)


class AdminLoginTurnstileTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        self.manager = User.objects.create_user(
            username="turnstile_manager",
            password="managersecret",
            is_staff=True,
        )

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="1x0000000000000000000000000000000AA",
    )
    def test_admin_login_page_renders_turnstile_widget_when_enabled(self):
        response = self.client.get("/admin/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "challenges.cloudflare.com/turnstile/v0/api.js")
        self.assertContains(response, 'class="cf-turnstile"')
        self.assertContains(response, 'data-sitekey="1x00000000000000000000AA"')
        self.assertContains(response, 'data-theme="light"')

    @override_settings(
        TURNSTILE_ENABLED=False,
        TURNSTILE_SITE_KEY="",
        TURNSTILE_SECRET_KEY="",
    )
    def test_admin_login_page_omits_turnstile_widget_when_disabled(self):
        response = self.client.get("/admin/login/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "challenges.cloudflare.com/turnstile/v0/api.js")
        self.assertNotContains(response, 'class="cf-turnstile"')

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="test-site-key",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_admin_login_post_missing_token_fails_validation(self):
        response = self.client.post("/admin/login/", {
            "username": "turnstile_manager",
            "password": "managersecret",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "Please complete the security challenge.")

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="test-site-key",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    @patch("inventory.forms.verify_turnstile_token", return_value=False)
    def test_admin_login_post_invalid_token_fails_validation(self, mock_verify):
        response = self.client.post("/admin/login/", {
            "username": "turnstile_manager",
            "password": "managersecret",
            "cf-turnstile-response": "bad-admin-token",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "Security verification failed. Please try again.")
        mock_verify.assert_called_once()

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="test-site-key",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    @patch("inventory.forms.verify_turnstile_token", return_value=True)
    def test_admin_login_post_valid_token_succeeds(self, mock_verify):
        response = self.client.post("/admin/login/", {
            "username": "turnstile_manager",
            "password": "managersecret",
            "cf-turnstile-response": "good-admin-token",
        })
        self.assertEqual(response.status_code, 302)
        mock_verify.assert_called_once()

    @override_settings(
        TURNSTILE_ENABLED=False,
        TURNSTILE_SITE_KEY="",
        TURNSTILE_SECRET_KEY="",
    )
    def test_admin_login_post_without_token_succeeds_when_disabled(self):
        response = self.client.post("/admin/login/", {
            "username": "turnstile_manager",
            "password": "managersecret",
        })
        self.assertEqual(response.status_code, 302)


class TurnstilePhase60IHardeningTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.core.cache import cache

        cache.clear()
        User = get_user_model()
        self.user = User.objects.create_user(
            username="hardened@shop.es",
            email="hardened@shop.es",
            password="StrongPass!123",
            is_active=True,
        )
        self.superadmin = User.objects.create_superuser(
            username="turnstile_super@shop.es",
            email="turnstile_super@shop.es",
            password="SuperStrong!123",
        )

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key-12345")
    @patch("urllib.request.urlopen")
    def test_verify_turnstile_token_validates_expected_action(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = json.dumps({"success": True, "action": "login"}).encode("utf-8")
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        self.assertTrue(verify_turnstile_token("tok", expected_action="login"))
        self.assertFalse(verify_turnstile_token("tok", expected_action="register"))

    def test_system_check_warns_when_turnstile_env_requested_without_keys(self):
        from inventory.checks import check_turnstile_configuration

        with override_settings(
            TURNSTILE_ENV_REQUESTED=True,
            TURNSTILE_SITE_KEY="",
            TURNSTILE_SECRET_KEY="",
            TURNSTILE_ENABLED=False,
        ):
            warnings = check_turnstile_configuration(None)
            self.assertEqual(len(warnings), 1)
            self.assertEqual(warnings[0].id, "inventory.W001")

        with override_settings(
            TURNSTILE_ENV_REQUESTED=True,
            TURNSTILE_SITE_KEY="pub-key",
            TURNSTILE_SECRET_KEY="sec-key",
            TURNSTILE_ENABLED=True,
        ):
            self.assertEqual(check_turnstile_configuration(None), [])

    def test_get_turnstile_config_status_exposes_non_secret_states(self):
        from inventory.services.turnstile_service import get_turnstile_config_status

        with override_settings(
            TURNSTILE_ENV_REQUESTED=True,
            TURNSTILE_SITE_KEY="pub",
            TURNSTILE_SECRET_KEY="secret-value-never-exposed",
            TURNSTILE_ENABLED=True,
        ):
            active = get_turnstile_config_status()
            self.assertEqual(active["status"], "active")
            self.assertNotIn("secret-value-never-exposed", str(active))

        with override_settings(
            TURNSTILE_ENV_REQUESTED=True,
            TURNSTILE_SITE_KEY="",
            TURNSTILE_SECRET_KEY="",
            TURNSTILE_ENABLED=False,
        ):
            misconf = get_turnstile_config_status()
            self.assertEqual(misconf["status"], "misconfigured")

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_login_renders_localized_action_and_preserves_username_on_turnstile_error(self):
        get_resp = self.client.get("/login/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'data-action="login"')
        self.assertContains(get_resp, 'data-language="en"')

        post_resp = self.client.post("/login/", {
            "username": "hardened@shop.es",
            "password": "StrongPass!123",
        })
        self.assertEqual(post_resp.status_code, 200)
        self.assertContains(post_resp, 'value="hardened@shop.es"')
        self.assertFalse(post_resp.context["user"].is_authenticated)

    @override_settings(
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_password_reset_enforces_turnstile_and_preserves_email(self):
        from django.core import mail

        mail.outbox.clear()
        get_resp = self.client.get("/password-reset/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'data-action="password_reset"')
        self.assertContains(get_resp, 'data-language="es"')

        missing_resp = self.client.post("/password-reset/", {"email": "hardened@shop.es"})
        self.assertEqual(missing_resp.status_code, 200)
        self.assertContains(missing_resp, 'value="hardened@shop.es"')
        self.assertEqual(len(mail.outbox), 0)

        with patch("inventory.forms.verify_turnstile_token", return_value=True) as mock_verify:
            ok_resp = self.client.post(
                "/password-reset/",
                {"email": "hardened@shop.es", "cf-turnstile-response": "ok-reset-tok"},
            )
        self.assertEqual(ok_resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mock_verify.call_args.kwargs.get("expected_action"), "password_reset")

    @override_settings(
        PASSWORD_RESET_RATE_LIMIT_ATTEMPTS=2,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_password_reset_rate_limit_blocks_excessive_requests(self):
        from django.core import mail

        mail.outbox.clear()
        for _idx in range(2):
            self.client.post("/password-reset/", {"email": "hardened@shop.es"})

        with patch("inventory.forms.verify_turnstile_token", return_value=True):
            throttled = self.client.post(
                "/password-reset/",
                {"email": "hardened@shop.es", "cf-turnstile-response": "ok-reset-tok"},
            )
        self.assertEqual(throttled.status_code, 200)
        self.assertContains(throttled, "Too many password reset requests")
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        IS_SAAS_MODE=True,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_verify_email_resend_enforces_turnstile(self):
        from django.contrib.auth import get_user_model
        from django.core import mail

        from inventory.models import Organization, OrganizationMembership, OrganizationRole

        User = get_user_model()
        unverified = User.objects.create_user(
            username="unverified@shop.es",
            email="unverified@shop.es",
            password="StrongPass!123",
            is_active=False,
        )
        org = Organization.objects.create(name="Resend Shop", slug="resend-shop", owner=unverified)
        OrganizationMembership.objects.create(
            organization=org,
            user=unverified,
            role=OrganizationRole.OWNER,
            is_active=True,
        )

        mail.outbox.clear()
        pending_get = self.client.get("/verify-email/pending/")
        self.assertEqual(pending_get.status_code, 200)
        self.assertContains(pending_get, 'data-action="verify_resend"')

        blocked = self.client.post("/verify-email/resend/", {"email": "unverified@shop.es"})
        self.assertEqual(blocked.status_code, 200)
        self.assertContains(blocked, 'id="verifyResendTurnstileError"')
        self.assertEqual(len(mail.outbox), 0)

        with patch("inventory.forms.verify_turnstile_token", return_value=True) as mock_verify:
            allowed = self.client.post(
                "/verify-email/resend/",
                {"email": "unverified@shop.es", "cf-turnstile-response": "ok-resend-tok"},
            )
        self.assertEqual(allowed.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mock_verify.call_args.kwargs.get("expected_action"), "verify_resend")

    @override_settings(
        TURNSTILE_ENV_REQUESTED=True,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY="test-secret-key",
    )
    def test_platform_admin_dashboard_shows_turnstile_status_badge(self):
        self.client.force_login(self.superadmin)
        resp = self.client.get("/platform-admin/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="platformTurnstileStatusBadge"')
        self.assertContains(resp, "Turnstile:")


class TurnstilePasswordResetConfirmAndUXTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        cls.user = User.objects.create_user(
            username="reset_turnstile@shop.es",
            email="reset_turnstile@shop.es",
            password="Initial!Password1",
        )

    def _build_reset_url(self) -> str:
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        uidb64 = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        return f"/reset/{uidb64}/{token}/"

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY=DUMMY_SECRET_ALWAYS_FAIL,
    )
    def test_password_reset_confirm_rejects_missing_or_failed_turnstile(self):
        reset_url = self._build_reset_url()
        get_resp = self.client.get(reset_url, follow=True)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'data-action="password_reset_confirm"')
        self.assertContains(get_resp, "rpTurnstileOnExpired")
        self.assertContains(get_resp, "Retry check")

        confirm_path = get_resp.request["PATH_INFO"]
        blocked_missing = self.client.post(
            confirm_path,
            {"new_password1": "NewStrong!Pass99", "new_password2": "NewStrong!Pass99"},
        )
        self.assertEqual(blocked_missing.status_code, 200)
        self.assertContains(blocked_missing, "Please complete the security challenge.", html=False)

        blocked_fail = self.client.post(
            confirm_path,
            {
                "new_password1": "NewStrong!Pass99",
                "new_password2": "NewStrong!Pass99",
                "cf-turnstile-response": "dummy-token",
            },
        )
        self.assertEqual(blocked_fail.status_code, 200)
        self.assertContains(blocked_fail, "Security verification failed", html=False)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Initial!Password1"))

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY=DUMMY_SECRET_ALWAYS_PASS,
    )
    def test_password_reset_confirm_succeeds_with_valid_turnstile_and_enforces_action(self):
        reset_url = self._build_reset_url()
        get_resp = self.client.get(reset_url, follow=True)
        confirm_path = get_resp.request["PATH_INFO"]

        with patch("inventory.forms.verify_turnstile_token", return_value=True) as mock_verify:
            ok_resp = self.client.post(
                confirm_path,
                {
                    "new_password1": "Updated!Pass2026",
                    "new_password2": "Updated!Pass2026",
                    "cf-turnstile-response": "valid-confirm-token",
                },
            )
        self.assertRedirects(ok_resp, "/reset/done/")
        self.assertEqual(mock_verify.call_args.kwargs.get("expected_action"), "password_reset_confirm")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Updated!Pass2026"))

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        TURNSTILE_ENABLED=False,
    )
    def test_password_reset_confirm_allows_submit_when_turnstile_disabled(self):
        reset_url = self._build_reset_url()
        get_resp = self.client.get(reset_url, follow=True)
        self.assertEqual(get_resp.status_code, 200)
        self.assertNotContains(get_resp, "cf-turnstile")

        ok_resp = self.client.post(
            get_resp.request["PATH_INFO"],
            {"new_password1": "Disabled!Pass2026", "new_password2": "Disabled!Pass2026"},
        )
        self.assertRedirects(ok_resp, "/reset/done/")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY=DUMMY_SECRET_ALWAYS_PASS,
    )
    def test_all_saas_auth_pages_and_privacy_bilingual_turnstile(self):
        for lang_code, expected_retry, expected_privacy in (
            ("en", "Retry check", "account recovery forms"),
            ("es", "Reintentar verificación", "recuperación de cuenta"),
        ):
            self.client.cookies["django_language"] = lang_code
            for url, action in (
                ("/login/", "login"),
                ("/register/", "register"),
                ("/password-reset/", "password_reset"),
                ("/verify-email/pending/", "verify_resend"),
            ):
                resp = self.client.get(url, HTTP_ACCEPT_LANGUAGE=lang_code)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, f'data-action="{action}"')
                self.assertContains(resp, expected_retry)

            priv = self.client.get("/privacy/", HTTP_ACCEPT_LANGUAGE=lang_code)
            self.assertEqual(priv.status_code, 200)
            self.assertContains(priv, expected_privacy)

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        TURNSTILE_ENABLED=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        TURNSTILE_SECRET_KEY=DUMMY_SECRET_ALWAYS_PASS,
        PASSWORD_RESET_RATE_LIMIT_ATTEMPTS=2,
    )
    def test_password_reset_confirm_rate_limit_blocks_excessive_attempts(self):
        reset_url = self._build_reset_url()
        get_resp = self.client.get(reset_url, follow=True)
        confirm_path = get_resp.request["PATH_INFO"]

        # Exhaust rate limit with mismatched passwords so token stays valid
        for _ in range(2):
            self.client.post(
                confirm_path,
                {
                    "new_password1": "Mismatch!Pass1",
                    "new_password2": "Different!Pass2",
                    "cf-turnstile-response": "valid-tok",
                },
            )

        throttled = self.client.post(
            confirm_path,
            {
                "new_password1": "Updated!Pass2026",
                "new_password2": "Updated!Pass2026",
                "cf-turnstile-response": "valid-tok",
            },
        )
        self.assertEqual(throttled.status_code, 200)
        self.assertContains(throttled, "Too many password reset attempts", html=False)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Initial!Password1"))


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
        from django.contrib.auth import get_user_model

        User = get_user_model()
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

                # Verify expiry / error / timeout / retry callback feedback on /login/
                page.goto(f"{self.live_server_url}/login/", wait_until="domcontentloaded")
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



