from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils.translation import gettext as _

from inventory.models import Pallet, Product, Provider, ProviderType


def ensure_walkin_provider(organization) -> Provider:
    """
    Idempotently provisions the default in-store walk-in buyout provider for `organization`.
    """
    if organization is None:
        raise ValueError("organization is required to ensure walk-in provider.")
    org_id = organization.pk if hasattr(organization, "pk") else int(organization)
    provider = Provider.objects.filter(
        organization_id=org_id,
        slug=Provider.WALK_IN_DEFAULT_SLUG,
    ).first()
    if provider is None:
        provider = Provider.objects.filter(
            organization_id=org_id,
            provider_type=ProviderType.WALK_IN,
        ).first()
    if provider is None:
        provider = Provider.objects.create(
            organization_id=org_id,
            name="Compra en Tienda / Particular",
            slug=Provider.WALK_IN_DEFAULT_SLUG,
            provider_type=ProviderType.WALK_IN,
            notes="Origen predeterminado para compras directas en tienda o a particulares.",
            is_active=True,
        )
    return provider


def build_intake_origin_choices(organization=None) -> list:
    """
    Builds grouped choices (<optgroup>) for the single sticky Origin selector on /intake/.
    Strictly omits commercial financial figures (purchase_price, estimated_value) so
    Sourcing Assistants never see confidential supplier costs.
    """
    choices: list = [("", _("— No Origin / Unspecified —"))]

    pallet_qs = Pallet.objects.select_related("provider")
    provider_qs = Provider.objects.filter(is_active=True)
    if organization is not None:
        org_id = organization.pk if hasattr(organization, "pk") else int(organization)
        pallet_qs = pallet_qs.filter(organization_id=org_id)
        provider_qs = provider_qs.filter(organization_id=org_id)

    pallets = list(pallet_qs.order_by("-number"))
    if pallets:
        pallet_options = []
        for pallet in pallets:
            label = f"{_('Pallet #')}{pallet.number} ({pallet.received_date.strftime('%Y-%m-%d')})"
            if pallet.provider_id and pallet.provider:
                label = f"{label} · {pallet.provider.name}"
            pallet_options.append((f"pallet:{pallet.pk}", label))
        choices.append((str(_("📦 Active Pallets")), pallet_options))

    providers = list(provider_qs.order_by("name"))
    if providers:
        provider_options = [
            (f"provider:{provider.pk}", f"{provider.type_icon} {provider.name}")
            for provider in providers
        ]
        choices.append((str(_("🏷️ Direct Origins (No Pallet)")), provider_options))

    return choices


def parse_origin_token(token: str, organization=None) -> tuple[Pallet | None, Provider | None]:
    """
    Parses a unified origin token ('pallet:<id>', 'provider:<id>', '', or 'none')
    into (pallet, provider). Raises ValidationError on invalid selections.
    """
    cleaned = (token or "").strip()
    if not cleaned or cleaned == "none":
        return None, None

    org_id = (organization.pk if hasattr(organization, "pk") else int(organization)) if organization is not None else None

    if cleaned.startswith("pallet:"):
        raw_id = cleaned.split(":", 1)[1]
        if not raw_id.isdigit():
            raise ValidationError(_("Invalid pallet selection."))
        qs = Pallet.objects.select_related("provider").filter(pk=int(raw_id))
        if org_id is not None:
            qs = qs.filter(organization_id=org_id)
        pallet = qs.first()
        if not pallet:
            raise ValidationError(_("Selected pallet no longer exists."))
        return pallet, pallet.provider

    if cleaned.startswith("provider:"):
        raw_id = cleaned.split(":", 1)[1]
        if not raw_id.isdigit():
            raise ValidationError(_("Invalid origin provider selection."))
        qs = Provider.objects.filter(pk=int(raw_id), is_active=True)
        if org_id is not None:
            qs = qs.filter(organization_id=org_id)
        provider = qs.first()
        if not provider:
            raise ValidationError(_("Selected origin provider is unavailable."))
        return None, provider

    raise ValidationError(_("Invalid product origin selection."))


def get_pallets_with_stats(organization=None):
    """
    Returns Pallet queryset annotated with active item count, sold count,
    and realized sales revenue for the Manager Pallets & Providers Hub.
    """
    qs = Pallet.objects.select_related("provider")
    if organization is not None:
        org_id = organization.pk if hasattr(organization, "pk") else int(organization)
        qs = qs.filter(organization_id=org_id)
    return (
        qs.annotate(
            products_count=Count(
                "products",
                filter=Q(products__is_deleted=False),
                distinct=True,
            ),
            sold_products_count=Count(
                "products",
                filter=Q(products__is_deleted=False, products__is_sold=True),
                distinct=True,
            ),
            realized_revenue=Coalesce(
                Sum(
                    "products__sale_price",
                    filter=Q(products__is_deleted=False, products__is_sold=True),
                ),
                Value(Decimal("0.00")),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
        )
        .order_by("-number")
    )


def get_providers_with_roi_stats(organization=None) -> list[dict]:
    """
    Computes Provider ROI & performance summaries in 3 bounded queries (no N+1).
    Prevents double-counting by summing Pallet.purchase_price for palletized stock
    and Product.acquisition_cost ONLY where pallet__isnull=True.
    """
    provider_qs = Provider.objects.all()
    pallet_base = Pallet.objects.filter(provider__isnull=False)
    product_base = Product.objects.filter(is_deleted=False, provider__isnull=False)
    if organization is not None:
        org_id = organization.pk if hasattr(organization, "pk") else int(organization)
        provider_qs = provider_qs.filter(organization_id=org_id)
        pallet_base = pallet_base.filter(organization_id=org_id)
        product_base = product_base.filter(organization_id=org_id)

    providers = list(provider_qs.order_by("name"))
    if not providers:
        return []

    zero = Decimal("0.00")
    dec_field = DecimalField(max_digits=12, decimal_places=2)

    pallet_stats_qs = pallet_base.values("provider_id").annotate(
        pallets_count=Count("id"),
        pallet_cost_total=Coalesce(Sum("purchase_price"), Value(zero), output_field=dec_field),
    )
    pallet_stats_map = {row["provider_id"]: row for row in pallet_stats_qs}

    product_stats_qs = product_base.values("provider_id").annotate(
        total_products_count=Count("id"),
        active_products_count=Count("id", filter=Q(is_sold=False)),
        sold_products_count=Count("id", filter=Q(is_sold=True)),
        standalone_cost_total=Coalesce(
            Sum("acquisition_cost", filter=Q(pallet__isnull=True)),
            Value(zero),
            output_field=dec_field,
        ),
        realized_revenue=Coalesce(
            Sum("sale_price", filter=Q(is_sold=True)),
            Value(zero),
            output_field=dec_field,
        ),
        active_stock_value=Coalesce(
            Sum(
                Coalesce("sale_price", "estimated_resale_price", Value(zero), output_field=dec_field),
                filter=Q(is_sold=False),
            ),
            Value(zero),
            output_field=dec_field,
        ),
    )
    product_stats_map = {row["provider_id"]: row for row in product_stats_qs}

    results = []
    for provider in providers:
        pal = pallet_stats_map.get(provider.pk, {})
        prod = product_stats_map.get(provider.pk, {})

        pallet_cost = pal.get("pallet_cost_total") or zero
        standalone_cost = prod.get("standalone_cost_total") or zero
        total_cost = pallet_cost + standalone_cost
        realized_revenue = prod.get("realized_revenue") or zero
        active_stock_value = prod.get("active_stock_value") or zero
        net_margin = realized_revenue - total_cost
        roi_pct = (
            ((net_margin / total_cost) * Decimal("100")).quantize(Decimal("0.1"))
            if total_cost > zero
            else None
        )

        results.append({
            "provider": provider,
            "pallets_count": pal.get("pallets_count", 0),
            "pallet_cost_total": pallet_cost,
            "standalone_cost_total": standalone_cost,
            "total_cost": total_cost,
            "total_products_count": prod.get("total_products_count", 0),
            "active_products_count": prod.get("active_products_count", 0),
            "sold_products_count": prod.get("sold_products_count", 0),
            "realized_revenue": realized_revenue,
            "active_stock_value": active_stock_value,
            "net_margin": net_margin,
            "roi_pct": roi_pct,
        })

    return results
