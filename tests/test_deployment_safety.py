import importlib
import io
import re
from decimal import Decimal
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.checks import run_checks
from django.core.management import call_command
from django.test import TestCase, override_settings

from config.settings import resolve_security_settings
from inventory.models import Plan
from inventory.permissions import ROLE_ASSISTANT, ROLE_MANAGER

User = get_user_model()


class DeploymentSafetyTests(TestCase):
    """Deployment readiness, entrypoint idempotence, twin-mode checks, and CI pipeline invariants."""

    def test_entrypoint_management_commands_are_idempotent_and_preserve_plan_edits(self):
        """Running setup_roles --no-demo-users and seed_saas_plans repeatedly preserves edits."""
        quiet = io.StringIO()
        call_command("setup_roles", "--no-demo-users", stdout=quiet)
        call_command("setup_roles", "--no-demo-users", stdout=quiet)
        self.assertEqual(Group.objects.filter(name__in=[ROLE_ASSISTANT, ROLE_MANAGER]).count(), 2)
        self.assertFalse(User.objects.filter(username__in=["manager", "assistant"]).exists())

        call_command("seed_saas_plans", stdout=quiet)
        call_command("seed_saas_plans", stdout=quiet)
        expected_codes = {"free-trial", "solo-pro", "shop-team", "unlimited"}
        self.assertTrue(expected_codes.issubset(set(Plan.objects.values_list("code", flat=True))))

        free_trial = Plan.objects.get(code="free-trial")
        free_trial.monthly_price_eur = Decimal("9.50")
        free_trial.description_es = "Edicion personalizada en runtime"
        free_trial.save(update_fields=["monthly_price_eur", "description_es"])

        call_command("seed_saas_plans", stdout=quiet)
        free_trial.refresh_from_db()
        self.assertEqual(free_trial.monthly_price_eur, Decimal("9.50"))
        self.assertEqual(free_trial.description_es, "Edicion personalizada en runtime")

    def test_migration_0040_ai_listings_copy_is_present_and_idempotent(self):
        """Migration 0040 ships AI-listings framing on free-trial and replays safely."""
        free_trial = Plan.objects.get(code="free-trial")
        self.assertIn("AI listings", free_trial.description)
        self.assertIn("anuncios con IA", free_trial.description_es)
        self.assertNotIn("100 monthly AI credits", free_trial.description)
        self.assertNotIn("100 créditos de IA al mes", free_trial.description_es)

        mig_0040 = importlib.import_module("inventory.migrations.0040_update_plan_ai_listings_copy")
        mig_0040.update_free_trial_ai_listings_copy(apps, None)

        free_trial.refresh_from_db()
        self.assertIn("AI listings", free_trial.description)
        self.assertIn("anuncios con IA", free_trial.description_es)

        # Simulate legacy 0034 descriptions and confirm forward helper upgrades them once.
        free_trial.description = "Base starter plan with 50 active products and 100 monthly AI credits."
        free_trial.description_es = "Plan inicial básico con 50 productos activos y 100 créditos de IA al mes."
        free_trial.save(update_fields=["description", "description_es"])

        mig_0040.update_free_trial_ai_listings_copy(apps, None)
        free_trial.refresh_from_db()
        self.assertIn("AI listings", free_trial.description)
        self.assertIn("anuncios con IA", free_trial.description_es)

    def test_production_deploy_checks_pass_for_storefront_and_saas_modes(self):
        """Django deployment checks report zero unsilenced warnings in storefront and SaaS modes."""
        base_env = {"SECRET_KEY": "deploy-check-strong-random-key-with-sufficient-entropy-0123456789"}
        resolved = resolve_security_settings(debug=False, is_testing=False, env=base_env)
        self.assertEqual(resolved["SILENCED_SYSTEM_CHECKS"], ["security.W008"])

        resolved_redirect = resolve_security_settings(
            debug=False,
            is_testing=False,
            env={**base_env, "SECURE_SSL_REDIRECT": "True"},
        )
        self.assertEqual(resolved_redirect["SILENCED_SYSTEM_CHECKS"], [])
        self.assertEqual(resolve_security_settings(debug=True, is_testing=False, env={})["SILENCED_SYSTEM_CHECKS"], [])

        for mode, urlconf, is_saas in (
            ("storefront", "config.urls", False),
            ("saas", "config.urls_saas", True),
        ):
            for cfg in (resolved, resolved_redirect):
                with self.subTest(mode=mode, ssl_redirect=cfg["SECURE_SSL_REDIRECT"]), override_settings(
                    DEBUG=False,
                    SECRET_KEY=cfg["SECRET_KEY"],
                    ALLOWED_HOSTS=["example.com", "127.0.0.1"],
                    ROOT_URLCONF=urlconf,
                    APP_MODE=mode,
                    IS_SAAS_MODE=is_saas,
                    SESSION_COOKIE_SECURE=cfg["SESSION_COOKIE_SECURE"],
                    CSRF_COOKIE_SECURE=cfg["CSRF_COOKIE_SECURE"],
                    SECURE_HSTS_SECONDS=cfg["SECURE_HSTS_SECONDS"],
                    SECURE_HSTS_INCLUDE_SUBDOMAINS=cfg["SECURE_HSTS_INCLUDE_SUBDOMAINS"],
                    SECURE_HSTS_PRELOAD=cfg["SECURE_HSTS_PRELOAD"],
                    SECURE_SSL_REDIRECT=cfg["SECURE_SSL_REDIRECT"],
                    SILENCED_SYSTEM_CHECKS=cfg["SILENCED_SYSTEM_CHECKS"],
                ):
                    issues = [msg for msg in run_checks(include_deployment_checks=True) if not msg.is_silenced()]
                    self.assertEqual(issues, [], f"Deploy check issues in {mode}: {issues}")

    @override_settings(
        ROOT_URLCONF="config.urls_saas",
        IS_SAAS_MODE=True,
        APP_MODE="saas",
        TURNSTILE_ENABLED=False,
        STRIPE_WEBHOOK_SECRET="",
    )
    def test_saas_mode_healthcheck_public_isolation_and_auth_matrix(self):
        """Verify Docker HEALTHCHECK root 200, public auth routes, storefront 404s, protected 302s, and webhooks."""
        for public_path in ("/", "/register/", "/login/", "/password-reset/", "/privacy/", "/terms/"):
            with self.subTest(public_path=public_path):
                resp = self.client.get(public_path)
                self.assertEqual(resp.status_code, 200)

        for isolated_path in (
            "/tienda/",
            "/categoria/bicicletas/",
            "/como-comprar/",
            "/aviso-legal/",
            "/privacidad/",
            "/cookies/",
        ):
            with self.subTest(isolated_path=isolated_path):
                resp = self.client.get(isolated_path)
                self.assertEqual(resp.status_code, 404)

        for protected_path in (
            "/dashboard/",
            "/intake/",
            "/account/",
            "/billing/subscribe/",
            "/billing/end-trial/",
            "/platform-admin/",
            "/platform-admin/plans/",
            "/platform-admin/feedback/",
            "/platform-admin/billing-lab/",
            "/platform-admin/billing-lab/end-trial/",
        ):
            with self.subTest(protected_path=protected_path):
                resp = self.client.get(protected_path)
                self.assertEqual(resp.status_code, 302)

        webhook_post = self.client.post("/webhooks/stripe/", data="{}", content_type="application/json")
        self.assertEqual(webhook_post.status_code, 503)
        webhook_get = self.client.get("/webhooks/stripe/")
        self.assertEqual(webhook_get.status_code, 405)

    @override_settings(
        ROOT_URLCONF="config.urls",
        IS_SAAS_MODE=False,
        APP_MODE="storefront",
    )
    def test_storefront_mode_isolates_saas_billing_and_webhook_routes(self):
        """Verify Storefront mode fails closed with HTTP 404 on anonymous SaaS billing, webhook, and lab routes."""
        for path in (
            "/billing/subscribe/",
            "/billing/end-trial/",
            "/webhooks/stripe/",
            "/platform-admin/billing-lab/",
            "/platform-admin/billing-lab/end-trial/",
        ):
            with self.subTest(method="GET", path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

        self.assertEqual(
            self.client.post("/webhooks/stripe/", data="{}", content_type="application/json").status_code,
            404,
        )
        self.assertEqual(self.client.post("/billing/end-trial/").status_code, 404)

    def test_ci_workflow_enforces_twin_deployment_and_safe_concurrency(self):
        """Verify ci.yml enforces deploy checks, PostgreSQL 16 integration, SaaS smoke tests, and safe concurrency."""
        workflow_path = Path(settings.BASE_DIR) / ".github" / "workflows" / "ci.yml"
        self.assertTrue(workflow_path.exists(), f"Missing CI workflow at {workflow_path}")
        content = workflow_path.read_text(encoding="utf-8")

        required_snippets = [
            "branches: [ master, main, staging ]",
            "cancel-in-progress: ${{ github.event_name == 'pull_request' }}",
            "manage.py check --deploy --fail-level WARNING",
            "postgres:16-alpine",
            "APP_MODE: saas",
            "--name saas-smoke-test",
            "postgres-integration",
            "docker-build-and-smoke-test",
            "tests.test_subscriber_feedback",
            "tests.test_stripe_billing",
            "tests.test_turnstile",
            "/platform-admin/feedback/",
            "/billing/end-trial/",
            "/platform-admin/billing-lab/end-trial/",
            "/webhooks/stripe/",
            "/password-reset/",
            'TURNSTILE_ENABLED="True"',
            "cf-turnstile",
            "pip-audit",
            "untranslated_entries()",
            "footer-app-mode",
            "(github.ref == 'refs/heads/master' || github.ref == 'refs/heads/staging' || startsWith(github.ref, 'refs/tags/v')) && github.event_name == 'push'",
            "type=raw,value=latest,enable=${{ github.ref == 'refs/heads/master' }}",
            "type=raw,value=staging,enable=${{ github.ref == 'refs/heads/staging' }}",
            'id="basicPlanCard"',
            'id="ctaStartTrial"',
            "Controla tu inventario, crea anuncios con IA de verdad",
            "Prueba de 14 días en Esencial",
            "prueba de 14 días en Esencial",
        ]
        for snippet in required_snippets:
            self.assertIn(snippet, content, f"Missing expected CI safety gate snippet: {snippet}")

        # Ensure postgres-integration (no Playwright Chromium installed) never pulls in browser test suites.
        pg_match = re.search(r"Gate 3b-2a(.*?)\n  [a-z0-9-]+:", content, re.DOTALL)
        self.assertIsNotNone(pg_match, "Missing Gate 3b-2a/2b section in ci.yml")
        pg_modules = sorted(set(re.findall(r"tests\.test_[a-z0-9_]+", pg_match.group(1))))
        self.assertIn("tests.test_turnstile", pg_modules)
        self.assertIn("tests.test_stripe_billing", pg_modules)
        for mod_path in pg_modules:
            if mod_path == "tests.test_deployment_safety":
                continue
            source_path = Path(settings.BASE_DIR) / f"{mod_path.replace('.', '/')}.py"
            self.assertTrue(source_path.exists(), f"Missing CI module {source_path}")
            mod_source = source_path.read_text(encoding="utf-8")
            self.assertIsNone(
                re.search(r"class\s+\w+\([^)]*StaticLiveServerTestCase", mod_source),
                f"{mod_path} must not define a StaticLiveServerTestCase suite",
            )
            self.assertNotIn("start_shared_browser", mod_source, f"{mod_path} must not launch Playwright browser")

        self.assertEqual(content.count("branches: [ master, main, staging ]"), 2)
        self.assertNotIn("grep -q 'id=\"heroPhoneMockup\"'", content)
        self.assertNotIn("grep -q 'id=\"registro\"'", content)
        self.assertNotIn('grep -q "Plan Negocios"', content)

        dependabot_path = Path(settings.BASE_DIR) / ".github" / "dependabot.yml"
        self.assertTrue(dependabot_path.exists(), f"Missing Dependabot configuration at {dependabot_path}")
        dep_content = dependabot_path.read_text(encoding="utf-8")
        self.assertIn('package-ecosystem: "pip"', dep_content)
        self.assertIn('package-ecosystem: "github-actions"', dep_content)
