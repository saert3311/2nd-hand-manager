from django.core.management.base import BaseCommand

from inventory.services.entitlements_service import seed_default_plans


class Command(BaseCommand):
    help = "Idempotently seed canonical SaaS plans and Tenant #1 without overwriting runtime edits unless --reset."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Reset canonical plans back to their shipped defaults (overwrites runtime edits).",
        )

    def handle(self, *args, **options):
        plans = seed_default_plans(reset=bool(options.get("reset", False)))
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(plans)} SaaS plans: {', '.join(sorted(plans.keys()))}"
            )
        )
