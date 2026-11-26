from django.core.management.base import BaseCommand

from inventory.services.entitlements_service import seed_default_plans


class Command(BaseCommand):
    help = "Idempotently seed canonical SaaS plans (free-trial, solo-pro, shop-team, unlimited) and Tenant #1."

    def handle(self, *args, **options):
        plans = seed_default_plans()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(plans)} SaaS plans: {', '.join(sorted(plans.keys()))}"
            )
        )
