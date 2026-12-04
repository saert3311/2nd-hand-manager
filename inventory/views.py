import io
import json
import zipfile
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Count, Max, Prefetch, Q
from django.http import HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import (
    PalletForm,
    ProductClarificationAnswerForm,
    ProductClarificationForm,
    ProductDirectClarificationForm,
    ProductIntakeForm,
    ProductUpdateForm,
    ProviderForm,
    TurnstileAuthenticationForm,
)
from .models import (
    Category,
    ClarificationCategory,
    ClarificationStatus,
    ComplianceVerdict,
    MarketplaceSite,
    Pallet,
    PlatformSyncReason,
    Product,
    ProductClarification,
    ProductCondition,
    ProductImage,
    ProductListingLink,
    ProductStatus,
    ProductStatusLog,
    Provider,
    PushSubscription,
    SaleChannelType,
)
from .permissions import is_assistant, is_manager, manager_required, require_active_organization
from .services.ai_service import (
    identify_intake_product,
    resolve_max_ai_photos_limit,
    sanitize_ai_research_data,
)
from .services.compliance_service import (
    evaluate_stage1_local_for_product,
    sanitize_policy_keywords,
    verify_product_compliance_ai,
)
from .services.entitlements_service import (
    InsufficientCreditsError,
    QuotaExceededError,
    check_product_quota,
    consume_credits,
    get_action_credit_cost,
    get_feature_override,
    get_limit,
    get_or_create_subscription,
    has_feature,
    refund_credits,
)
from .services.image_service import (
    MAX_IMAGES_PER_PRODUCT,
    process_and_convert_to_webp,
    validate_image_file,
    validate_images_count,
)
from .services.origin_service import (
    get_pallets_with_stats,
    get_providers_with_roi_stats,
    parse_origin_token,
)
from .services.search_service import build_search_query
from .services.trash_service import (
    empty_all_trash,
    get_trash_metrics,
    purge_expired_trash,
    purge_product_and_media,
)

PAGE_SIZE = 20
ALLOWED_PAGE_SIZES: tuple[int, ...] = (20, 50, 100)
DASHBOARD_PER_PAGE_SESSION_KEY = "dashboard_per_page"


def _resolve_dashboard_page_size(request) -> int:
    """Resolve and persist a whitelisted dashboard page size from query params or session."""
    raw_per_page = request.GET.get("per_page", "").strip()
    if raw_per_page:
        try:
            requested = int(raw_per_page)
        except ValueError:
            requested = None
        if requested in ALLOWED_PAGE_SIZES:
            if request.session.get(DASHBOARD_PER_PAGE_SESSION_KEY) != requested:
                request.session[DASHBOARD_PER_PAGE_SESSION_KEY] = requested
            return requested

    saved = request.session.get(DASHBOARD_PER_PAGE_SESSION_KEY)
    if isinstance(saved, int) and saved in ALLOWED_PAGE_SIZES:
        return saved
    if isinstance(saved, str) and saved.isdigit() and int(saved) in ALLOWED_PAGE_SIZES:
        return int(saved)
    return PAGE_SIZE


def _is_ai_rate_limited(user_id: int) -> bool:
    """Enforce a per-user sliding rate limit on paid AI API endpoints."""
    limit = getattr(settings, "AI_RATE_LIMIT_REQUESTS", 20)
    window = getattr(settings, "AI_RATE_LIMIT_WINDOW_SECONDS", 60)
    cache_key = f"ai_rate:{user_id}"
    count = cache.get(cache_key, 0)
    if count >= limit:
        return True
    cache.set(cache_key, count + 1, timeout=window)
    return False


def _get_request_org(request):
    """Returns the authenticated user's active approved Organization or raises PermissionDenied."""
    return require_active_organization(request)


def _entitlement_denied_response(request, message, status_code=403, code="feature_disabled"):
    """Returns structured JSON for AJAX/API callers or a styled HTML page at HTTP 402/403."""
    accept_header = request.headers.get("Accept", "")
    is_json = request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in accept_header
    if is_json:
        return JsonResponse({"success": False, "code": code, "error": str(message)}, status=status_code)
    messages.error(request, str(message))
    return render(
        request,
        "inventory/entitlement_denied.html",
        {
            "denied_message": str(message),
            "denied_code": code,
            "status_code": status_code,
        },
        status=status_code,
    )


def _require_feature(request, organization, feature_key: str, message: str):
    """Returns None if `feature_key` is enabled for `organization`, else an HTTP 403 denied response."""
    if has_feature(organization, feature_key):
        return None
    return _entitlement_denied_response(request, message, status_code=403, code="feature_disabled")


class CustomLoginView(LoginView):
    template_name = "registration/login.html"
    authentication_form = TurnstileAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self):
        user = self.request.user
        org = getattr(self.request, "organization", None)
        if is_assistant(user, organization=org) and not is_manager(user, organization=org):
            return reverse_lazy("inventory:intake")
        return reverse_lazy("inventory:dashboard")



class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("inventory:login")


def root_redirect_view(request):
    """
    Directs visitors based on their login state and role.
    """
    if not request.user.is_authenticated:
        return redirect("inventory:login")
    org = getattr(request, "organization", None)
    if is_assistant(request.user, organization=org) and not is_manager(request.user, organization=org):
        return redirect("inventory:intake")
    return redirect("inventory:dashboard")


@login_required
def product_intake_view(request):
    """
    Mobile-first rapid product intake for assistants and managers.
    Captures raw notes, pallet attribution, and up to 10 photos, auto-converting them to WebP.
    Maintains sticky pallet selection across consecutive requests via session.
    """
    org = _get_request_org(request)
    can_use_pallets = has_feature(org, "inventory_pallets")
    quota_exceeded = False
    if request.method == "POST":
        form = ProductIntakeForm(request.POST, organization=org, can_use_pallets=can_use_pallets)
        files = request.FILES.getlist("images")

        # Validate photos
        has_file_errors = False
        max_photos = get_limit(org, "max_photos_per_product") or MAX_IMAGES_PER_PRODUCT
        if not files:
            form.add_error(None, _("Please attach at least one photo of the product."))
            has_file_errors = True
        else:
            try:
                validate_images_count(files)
                if max_photos < MAX_IMAGES_PER_PRODUCT and len(files) > max_photos:
                    raise ValidationError(
                        _("Photo limit exceeded (maximum %(limit)d photos per product on your plan).")
                        % {"limit": max_photos}
                    )
                for f in files:
                    validate_image_file(f)
            except ValidationError as e:
                form.add_error(None, e.message if hasattr(e, "message") else str(e))
                has_file_errors = True

        if form.is_valid() and not has_file_errors:
            try:
                with transaction.atomic():
                    check_product_quota(org, lock=True)
                    product = form.save(commit=False)
                    product.organization = org
                    product.created_by = request.user
                    product.save()

                    for idx, uploaded_file in enumerate(files):
                        webp_file = process_and_convert_to_webp(uploaded_file)
                        ProductImage.objects.create(
                            product=product,
                            image=webp_file,
                            order=idx,
                        )

                # Persist sticky origin in session only when pallet/origin tracking is enabled
                if can_use_pallets:
                    if product.pallet_id:
                        request.session["last_intake_origin"] = f"pallet:{product.pallet_id}"
                    elif product.provider_id:
                        request.session["last_intake_origin"] = f"provider:{product.provider_id}"
                    else:
                        request.session["last_intake_origin"] = "none"

                messages.success(
                    request,
                    _("Product #%(id)s cataloged successfully with %(count)d photo%(plural)s!")
                    % {
                        "id": product.id,
                        "count": len(files),
                        "plural": "s" if len(files) > 1 else "",
                    },
                )
                return redirect("inventory:intake")
            except QuotaExceededError as exc:
                form.add_error(None, str(exc))
                quota_exceeded = True
            except Exception as exc:
                form.add_error(None, _("Error saving product: %(error)s") % {"error": exc})
    else:
        initial_data = {}
        if can_use_pallets:
            last_origin = request.session.get("last_intake_origin")
            initial_pallet = None
            initial_origin = ""

            if isinstance(last_origin, str) and last_origin and last_origin != "none":
                try:
                    initial_pallet, initial_provider = parse_origin_token(last_origin, organization=org)
                    if initial_pallet:
                        initial_origin = f"pallet:{initial_pallet.pk}"
                    elif initial_provider:
                        initial_origin = f"provider:{initial_provider.pk}"
                except ValidationError:
                    initial_pallet = None

            if not initial_origin and last_origin != "none":
                initial_pallet = Pallet.objects.filter(organization=org).order_by("-number").first()
                if initial_pallet:
                    initial_origin = f"pallet:{initial_pallet.pk}"

            initial_data = {"origin": initial_origin}
            if initial_pallet:
                initial_data["pallet"] = initial_pallet.pk

        form = ProductIntakeForm(initial=initial_data, organization=org, can_use_pallets=can_use_pallets)

    recent_products = (
        Product.objects.for_organization(org)
        .filter(created_by=request.user)
        .order_by("-created_at")[:5]
    )

    context = {
        "form": form,
        "can_use_pallets": can_use_pallets,
        "can_use_initial_policy": has_feature(org, "initial_policy_check"),
        "max_images": get_limit(org, "max_photos_per_product") or MAX_IMAGES_PER_PRODUCT,
        "max_ai_photos": resolve_max_ai_photos_limit(org),
        "recent_products": recent_products,
    }
    return render(request, "inventory/intake.html", context, status=402 if quota_exceeded else 200)


@login_required
def intake_identify_view(request):
    """
    Asynchronous pre-flight AI identification endpoint for the intake screen.
    Validates uploaded image files, reads image bytes in memory, and passes
    them to Gemini Multimodal Vision API. Returns JSON response.
    """
    if request.method != "POST":
        return JsonResponse({"success": False, "error": _("Method not allowed. Use POST.")}, status=405)

    org = _get_request_org(request)

    if _is_ai_rate_limited(request.user.pk):
        return JsonResponse(
            {"success": False, "error": _("Too many AI requests. Please wait a moment and try again.")},
            status=429,
        )

    files = request.FILES.getlist("images")
    if not files:
        return JsonResponse(
            {"success": False, "error": _("Please attach at least one photo to identify the product.")},
            status=400,
        )

    try:
        validate_images_count(files)
        for f in files:
            validate_image_file(f)
    except ValidationError as e:
        return JsonResponse(
            {"success": False, "error": e.message if hasattr(e, "message") else str(e)},
            status=400,
        )

    try:
        cost, remaining = consume_credits(org, "intake_identify", user=request.user)
    except InsufficientCreditsError as exc:
        return JsonResponse(
            {"success": False, "code": "insufficient_credits", "error": str(exc)},
            status=402,
        )

    raw_note = request.POST.get("raw_note", "").strip()[:5000]
    language = get_language() or "es"
    max_ai_photos = resolve_max_ai_photos_limit(org)

    images_bytes = [f.read() for f in files[:max_ai_photos]]
    can_use_initial_policy = has_feature(org, "initial_policy_check")
    try:
        result = identify_intake_product(
            images_bytes=images_bytes,
            raw_note=raw_note,
            language=language,
            user=request.user,
            organization=org,
            max_ai_photos=max_ai_photos,
            run_stage1_check=can_use_initial_policy,
        )
    except Exception as exc:
        if cost > 0:
            remaining = refund_credits(org, cost, user=request.user, reason=str(exc))
        return JsonResponse({"success": False, "error": str(exc)}, status=500)

    if not result.get("success") and cost > 0:
        remaining = refund_credits(org, cost, user=request.user, reason=str(result.get("error") or "intake_failed"))

    if result.get("success") and not has_feature(org, "ai_pricing"):
        result["estimated_retail_price"] = None
        result["estimated_resale_price"] = None
        result["pricing_locked"] = True

    result["ai_credits_remaining"] = remaining
    return JsonResponse(result, status=200)


def _apply_dashboard_scope_filters(qs, platform_filter: str, pallet_filter: str, provider_filter: str):
    if platform_filter:
        qs = qs.filter(
            listing_links__site__slug=platform_filter,
            listing_links__is_active=True,
        ).distinct()
    if pallet_filter == "none":
        qs = qs.filter(pallet__isnull=True)
    elif pallet_filter.isdigit():
        qs = qs.filter(pallet_id=int(pallet_filter))
    if provider_filter == "none":
        qs = qs.filter(provider__isnull=True)
    elif provider_filter.isdigit():
        qs = qs.filter(provider_id=int(provider_filter))
    return qs


@login_required
def dashboard_view(request):
    """
    Catalog overview dashboard with status filters, platform filtering,
    multi-field search, and server-side pagination, strictly scoped to `request.organization`.
    """
    org = _get_request_org(request)
    status_filter = request.GET.get("status", "all").strip().lower()
    search_query = request.GET.get("q", "").strip()
    platform_filter = request.GET.get("platform", "").strip().lower()
    channel_filter = request.GET.get("channel", "").strip().lower()
    sync_filter = request.GET.get("sync", "").strip().lower()
    org_sub = get_or_create_subscription(org) if org else None
    org_override = get_feature_override(org) if org else None
    can_use_pallets = has_feature(org, "inventory_pallets", subscription=org_sub, override=org_override)
    pallet_filter = request.GET.get("pallet", "").strip() if can_use_pallets else ""
    provider_filter = request.GET.get("provider", "").strip() if can_use_pallets else ""
    can_use_initial_policy = has_feature(org, "initial_policy_check", subscription=org_sub, override=org_override)
    can_use_ai_policy = has_feature(org, "ai_policy_analyzer", subscription=org_sub, override=org_override)
    can_use_compliance = can_use_initial_policy or can_use_ai_policy
    compliance_filter = request.GET.get("compliance", "").strip().lower() if can_use_compliance else ""
    per_page = _resolve_dashboard_page_size(request)

    # Query only marketplace sites that have at least one active published product in this org
    available_platforms = (
        MarketplaceSite.objects.filter(
            product_links__is_active=True,
            product_links__product__organization=org,
            product_links__product__is_deleted=False,
        )
        .annotate(
            published_count=Count(
                "product_links__product",
                filter=Q(
                    product_links__is_active=True,
                    product_links__product__organization=org,
                    product_links__product__is_deleted=False,
                ),
                distinct=True,
            )
        )
        .filter(published_count__gt=0)
        .order_by("order", "name")
    )

    if can_use_pallets:
        available_pallets = (
            Pallet.objects.filter(organization=org)
            .select_related("provider")
            .annotate(
                products_count=Count(
                    "products",
                    filter=Q(products__is_deleted=False),
                    distinct=True,
                )
            )
            .order_by("-number")
        )
        unassigned_products_count = Product.objects.for_organization(org).filter(
            is_deleted=False, pallet__isnull=True
        ).count()

        available_providers = (
            Provider.objects.filter(organization=org)
            .annotate(
                products_count=Count(
                    "products",
                    filter=Q(products__is_deleted=False),
                    distinct=True,
                )
            )
            .order_by("name")
        )
        no_provider_count = Product.objects.for_organization(org).filter(
            is_deleted=False, provider__isnull=True
        ).count()
    else:
        available_pallets = []
        unassigned_products_count = 0
        available_providers = []
        no_provider_count = 0

    products = _apply_dashboard_scope_filters(
        Product.objects.for_organization(org)
        .select_related("category", "sold_marketplace", "pallet", "provider")
        .prefetch_related(
            Prefetch("images", queryset=ProductImage.objects.order_by("order", "id")),
            "listing_links__site",
        ),
        platform_filter,
        pallet_filter,
        provider_filter,
    )

    can_manage = is_manager(request.user, organization=org)
    if status_filter == "erased":
        if not can_manage:
            messages.warning(request, _("This product has been moved to trash and is not accessible."))
            return redirect("inventory:dashboard")
        products = products.filter(is_deleted=True)
    else:
        products = products.filter(is_deleted=False)
        if status_filter == "active":
            products = products.filter(is_sold=False)
        elif status_filter == "sold":
            products = products.filter(is_sold=True)
            if channel_filter == "in_store":
                products = products.filter(sold_channel_type=SaleChannelType.IN_STORE)
            elif channel_filter == "marketplace":
                products = products.filter(sold_channel_type=SaleChannelType.MARKETPLACE)
                if platform_filter:
                    products = products.filter(sold_marketplace__slug=platform_filter)
            elif channel_filter == "other":
                products = products.filter(sold_channel_type=SaleChannelType.OTHER)
        elif status_filter == "awaiting_info":
            products = products.filter(
                Q(status=ProductStatus.AWAITING_INFO) | Q(clarifications__status=ClarificationStatus.PENDING, is_sold=False)
            ).distinct()
        elif status_filter == "price_pending":
            products = products.filter(status=ProductStatus.PRICE_PENDING)
        elif status_filter == "published":
            products = products.filter(status=ProductStatus.PUBLISHED)
            if sync_filter == "out_of_sync":
                products = products.filter(needs_platform_sync=True)
        elif status_filter == "blocked":
            products = products.filter(status=ProductStatus.BLOCKED)
        elif status_filter == "ready":
            products = products.filter(status=ProductStatus.READY)
        elif status_filter == "draft":
            products = products.filter(status=ProductStatus.DRAFT)

    search_q = build_search_query(search_query, scope="internal") if search_query else Q()
    if search_query:
        products = products.filter(search_q).distinct()

    if compliance_filter == "flagged":
        products = products.filter(
            compliance_status__in=[ComplianceVerdict.MANUAL_REVIEW, ComplianceVerdict.REJECTED]
        )

    # Calculate status counts (scoped to organization, platform, pallet, provider, and search filters)
    counts_qs = _apply_dashboard_scope_filters(
        Product.objects.for_organization(org),
        platform_filter,
        pallet_filter,
        provider_filter,
    )
    if search_query:
        counts_qs = counts_qs.filter(search_q)

    counts = counts_qs.aggregate(
        total_count=Count("id", filter=Q(is_deleted=False), distinct=True),
        ready_count=Count("id", filter=Q(status=ProductStatus.READY, is_deleted=False), distinct=True),
        active_count=Count("id", filter=Q(is_sold=False, is_deleted=False), distinct=True),
        price_pending_count=Count("id", filter=Q(status=ProductStatus.PRICE_PENDING, is_deleted=False), distinct=True),
        awaiting_info_count=Count(
            "id",
            filter=(Q(status=ProductStatus.AWAITING_INFO) | Q(clarifications__status=ClarificationStatus.PENDING, is_sold=False)) & Q(is_deleted=False),
            distinct=True,
        ),
        sold_count=Count("id", filter=Q(status=ProductStatus.SOLD, is_deleted=False), distinct=True),
        sold_in_store_count=Count(
            "id",
            filter=Q(status=ProductStatus.SOLD, sold_channel_type=SaleChannelType.IN_STORE, is_deleted=False),
            distinct=True,
        ),
        sold_marketplace_count=Count(
            "id",
            filter=Q(status=ProductStatus.SOLD, sold_channel_type=SaleChannelType.MARKETPLACE, is_deleted=False),
            distinct=True,
        ),
        sold_other_count=Count(
            "id",
            filter=Q(status=ProductStatus.SOLD, sold_channel_type=SaleChannelType.OTHER, is_deleted=False),
            distinct=True,
        ),
        published_count=Count("id", filter=Q(status=ProductStatus.PUBLISHED, is_deleted=False), distinct=True),
        out_of_sync_count=Count(
            "id",
            filter=Q(status=ProductStatus.PUBLISHED, needs_platform_sync=True, is_deleted=False),
            distinct=True,
        ),
        blocked_count=Count("id", filter=Q(status=ProductStatus.BLOCKED, is_deleted=False), distinct=True),
        erased_count=Count("id", filter=Q(is_deleted=True), distinct=True),
        flagged_compliance_count=Count(
            "id",
            filter=Q(
                compliance_status__in=[ComplianceVerdict.MANUAL_REVIEW, ComplianceVerdict.REJECTED],
                is_deleted=False,
            ),
            distinct=True,
        ),
    )

    paginator = Paginator(products, per_page)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    # Elided page range for cleaner pagination bar when many pages exist
    elided_page_range = (
        paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1)
        if paginator.num_pages > 1
        else []
    )

    # Clean query string for pagination links preserving status, platform, search & page size
    extra_params = request.GET.copy()
    extra_params.pop("page", None)
    if not can_use_pallets:
        extra_params.pop("pallet", None)
        extra_params.pop("provider", None)
    if not can_use_compliance:
        extra_params.pop("compliance", None)
    if per_page != PAGE_SIZE:
        extra_params["per_page"] = str(per_page)
    else:
        extra_params.pop("per_page", None)
    query_string = extra_params.urlencode()

    # Base query string for page-size pills (resets page to 1, preserves active filters)
    per_page_params = extra_params.copy()
    per_page_params.pop("per_page", None)
    per_page_base_query = per_page_params.urlencode()

    trash_metrics = get_trash_metrics(organization=org) if status_filter == "erased" else None

    search_other_tabs = []
    if search_query and paginator.count == 0:
        tab_candidates = [
            ("all", _("All"), "📋", counts["total_count"] or 0, True),
            ("ready", _("Ready to Publish"), "✨", counts["ready_count"] or 0, True),
            ("published", _("Published"), "🚀", counts["published_count"] or 0, True),
            ("price_pending", _("Price Pending"), "🏷️", counts["price_pending_count"] or 0, True),
            ("awaiting_info", _("Doubts"), "❓", counts["awaiting_info_count"] or 0, True),
            ("sold", _("Sold"), "💰", counts["sold_count"] or 0, True),
            ("blocked", _("Blocked"), "⛔", counts["blocked_count"] or 0, True),
            ("erased", _("Trash"), "🗑️", counts["erased_count"] or 0, can_manage),
        ]
        for tab_slug, tab_label, tab_icon, tab_count, is_allowed in tab_candidates:
            if is_allowed and tab_slug != status_filter and tab_count > 0:
                search_other_tabs.append(
                    {
                        "status": tab_slug,
                        "label": tab_label,
                        "icon": tab_icon,
                        "count": tab_count,
                    }
                )

    context = {
        "page_obj": page_obj,
        "products": page_obj,
        "paginator": paginator,
        "elided_page_range": elided_page_range,
        "query_string": query_string,
        "status_filter": status_filter,
        "search_query": search_query,
        "search_other_tabs": search_other_tabs,
        "platform_filter": platform_filter,
        "available_platforms": available_platforms,
        "can_use_pallets": can_use_pallets,
        "pallet_filter": pallet_filter,
        "available_pallets": available_pallets,
        "unassigned_products_count": unassigned_products_count,
        "provider_filter": provider_filter,
        "available_providers": available_providers,
        "no_provider_count": no_provider_count,
        "total_count": counts["total_count"] or 0,
        "ready_count": counts["ready_count"] or 0,
        "active_count": counts["active_count"] or 0,
        "price_pending_count": counts["price_pending_count"] or 0,
        "awaiting_info_count": counts["awaiting_info_count"] or 0,
        "sold_count": counts["sold_count"] or 0,
        "sold_in_store_count": counts["sold_in_store_count"] or 0,
        "sold_marketplace_count": counts["sold_marketplace_count"] or 0,
        "sold_other_count": counts["sold_other_count"] or 0,
        "channel_filter": channel_filter,
        "sync_filter": sync_filter,
        "compliance_filter": compliance_filter,
        "can_use_compliance": can_use_compliance,
        "published_count": counts["published_count"] or 0,
        "out_of_sync_count": counts["out_of_sync_count"] or 0,
        "blocked_count": counts["blocked_count"] or 0,
        "erased_count": (counts["erased_count"] or 0) if can_manage else 0,
        "flagged_compliance_count": (counts["flagged_compliance_count"] or 0) if can_use_compliance else 0,
        "trash_metrics": trash_metrics,
        "can_manage": can_manage,
        "per_page": per_page,
        "allowed_page_sizes": ALLOWED_PAGE_SIZES,
        "default_page_size": PAGE_SIZE,
        "per_page_base_query": per_page_base_query,
    }
    return render(request, "inventory/dashboard.html", context)


@login_required
def product_detail_view(request, pk):
    """
    Product staging detail view: inspect photos, copy listing copy,
    download ZIP, and edit pricing / sold status, scoped to `request.organization`.
    """
    org = _get_request_org(request)
    can_manage = is_manager(request.user, organization=org)
    org_sub = get_or_create_subscription(org) if org else None
    org_override = get_feature_override(org) if org else None
    can_use_pallets = has_feature(org, "inventory_pallets", subscription=org_sub, override=org_override)
    can_use_storefront = has_feature(org, "public_storefront", subscription=org_sub, override=org_override)
    can_use_team = has_feature(org, "team_assistants", subscription=org_sub, override=org_override)
    can_use_initial_policy = has_feature(org, "initial_policy_check", subscription=org_sub, override=org_override)
    can_use_ai_policy = has_feature(org, "ai_policy_analyzer", subscription=org_sub, override=org_override)
    can_use_compliance = can_use_initial_policy or can_use_ai_policy
    can_use_product_audit_log = has_feature(org, "product_audit_log", subscription=org_sub, override=org_override)

    prefetch_relations = [
        "images",
        "listing_links__site",
        "clarifications__asked_by",
        "clarifications__answered_by",
    ]
    if can_use_product_audit_log:
        prefetch_relations.append(
            Prefetch(
                "status_logs",
                queryset=ProductStatusLog.objects.select_related("changed_by").order_by("-created_at"),
            )
        )

    product = get_object_or_404(
        Product.objects.for_organization(org)
        .select_related("category", "pallet", "provider")
        .prefetch_related(*prefetch_relations),
        pk=pk,
    )

    if product.is_deleted and not can_manage:
        messages.warning(request, _("This product has been moved to trash and is not accessible."))
        return redirect("inventory:dashboard")

    if request.method == "POST":
        if not can_manage:
            messages.error(request, _("Manager privileges required to edit product details."))
            return redirect("inventory:product_detail", pk=pk)

        form = ProductUpdateForm(
            request.POST,
            instance=product,
            organization=org,
            can_use_pallets=can_use_pallets,
            can_use_storefront=can_use_storefront,
        )
        if form.is_valid():
            from datetime import timedelta

            updated_product = form.save(commit=False)
            if updated_product.is_sold:
                if not updated_product.sold_at:
                    updated_product.sold_at = timezone.now()
                updated_product.is_reserved = False
                updated_product.reserved_until = None
            else:
                updated_product.sold_at = None
                if updated_product.is_reserved and not updated_product.reserved_until:
                    updated_product.reserved_until = timezone.now() + timedelta(hours=24)
                elif not updated_product.is_reserved:
                    updated_product.reserved_until = None
            updated_product.save(changed_by=request.user)

            max_photos = get_limit(org, "max_photos_per_product") or MAX_IMAGES_PER_PRODUCT
            files = request.FILES.getlist("images")
            if files:
                current_count = product.images.count()
                if current_count + len(files) <= max_photos:
                    with transaction.atomic():
                        max_order = product.images.aggregate(m=Max("order"))["m"]
                        start_order = 0 if max_order is None else max_order + 1
                        for idx, uploaded_file in enumerate(files):
                            webp_file = process_and_convert_to_webp(uploaded_file)
                            ProductImage.objects.create(
                                product=product,
                                image=webp_file,
                                order=start_order + idx,
                            )
                        if files:
                            product.add_platform_sync_reasons(
                                PlatformSyncReason.PHOTOS,
                                user=request.user,
                                commit=True,
                            )

            messages.success(request, _("Product listing updated successfully."))
            return redirect("inventory:product_detail", pk=pk)
    else:
        form = ProductUpdateForm(
            instance=product,
            organization=org,
            can_use_pallets=can_use_pallets,
            can_use_storefront=can_use_storefront,
        )

    active_sites = MarketplaceSite.objects.filter(is_active=True).order_by("order", "name")
    if not can_use_compliance:
        compliance_report = {}
    elif product.compliance_report:
        compliance_report = product.compliance_report
    elif can_use_initial_policy:
        compliance_report = evaluate_stage1_local_for_product(product)["report"]
    else:
        compliance_report = {}
    compliance_matrix_dict = compliance_report.get("platform_matrix") or {}
    links_by_site = {link.site_id: link for link in product.listing_links.all()}
    site_links_data = [
        {"site": s, "link": links_by_site.get(s.id), "compliance": compliance_matrix_dict.get(s.slug)}
        for s in active_sites
    ]
    active_site_ids = {s.id for s in active_sites}
    active_listing_links = []
    for s in active_sites:
        if s.id in links_by_site and links_by_site[s.id].is_active:
            link_obj = links_by_site[s.id]
            link_obj.compliance_status_info = compliance_matrix_dict.get(s.slug)
            active_listing_links.append(link_obj)
    unlinked_sites = [
        s for s in active_sites
        if s.id not in links_by_site or not links_by_site[s.id].is_active
    ]
    extra_inactive_links = [
        link for link in product.listing_links.all()
        if link.site_id not in active_site_ids
    ]

    all_clarifications = list(product.clarifications.all())
    pending_clarifications = [c for c in all_clarifications if c.status == ClarificationStatus.PENDING]
    resolved_clarifications = [c for c in all_clarifications if c.status == ClarificationStatus.RESOLVED]
    has_unapplied_clarifications = bool(resolved_clarifications)

    max_photos = get_limit(org, "max_photos_per_product") or MAX_IMAGES_PER_PRODUCT
    available_slots = max(0, max_photos - product.images.count())
    pallet_provider_map = (
        {
            str(p.pk): (str(p.provider_id) if p.provider_id else "")
            for p in Pallet.objects.filter(organization=org).only("id", "provider_id")
        }
        if can_manage and can_use_pallets
        else {}
    )

    ai_research_data, has_ai_research_insights = sanitize_ai_research_data(product.ai_research_data)

    context = {
        "product": product,
        "form": form,
        "can_manage": can_manage,
        "can_use_pallets": can_use_pallets,
        "can_use_storefront": can_use_storefront,
        "can_use_team": can_use_team,
        "can_use_initial_policy": can_use_initial_policy,
        "can_use_ai_policy": can_use_ai_policy,
        "can_use_compliance": can_use_compliance,
        "can_use_product_audit_log": can_use_product_audit_log,
        "has_compliance_alert": bool(can_use_compliance and product.compliance_status != ComplianceVerdict.APPROVED),
        "is_readiness_complete": bool(
            product.images.exists()
            and product.ai_title
            and product.ai_description
            and product.sale_price
            and (not can_use_compliance or product.compliance_status == ComplianceVerdict.APPROVED)
        ),
        "ai_research_data": ai_research_data,
        "has_ai_research_insights": has_ai_research_insights,
        "pallet_provider_map_json": json.dumps(pallet_provider_map),
        "available_slots": available_slots,
        "site_links_data": site_links_data,
        "active_listing_links": active_listing_links,
        "unlinked_sites": unlinked_sites,
        "extra_inactive_links": extra_inactive_links,
        "pending_clarifications": pending_clarifications,
        "resolved_clarifications": resolved_clarifications,
        "has_unapplied_clarifications": has_unapplied_clarifications,
        "status_logs": product.status_logs.all() if can_use_product_audit_log else [],
        "clarification_form": ProductClarificationForm(),
        "direct_clarification_form": ProductDirectClarificationForm(),
        "answer_form": ProductClarificationAnswerForm(),
        "categories": ClarificationCategory.choices,
        "compliance_report": compliance_report,
        "compliance_platforms": list(compliance_matrix_dict.values()) if isinstance(compliance_matrix_dict, dict) else [],
        "compliance_clauses": (
            product.compliance_matched_clauses
            if (can_use_compliance and product.compliance_report)
            else (compliance_report.get("matched_clauses") or [])
        ),
        "compliance_telemetry": compliance_report.get("telemetry") or {},
        "compliance_sanitized_actions": compliance_report.get("sanitized_actions") or [],
        "compliance_policy_keywords": (
            sanitize_policy_keywords(getattr(product, "ai_policy_keywords", None))
            if (can_use_compliance and request.user.is_superuser)
            else []
        ),
        "compliance_summary": (
            product.compliance_summary_localized
            if (can_use_compliance and product.compliance_report)
            else (compliance_report.get("summary") or "")
        ),
    }
    return render(request, "inventory/product_detail.html", context)


@login_required
def product_add_direct_clarification_view(request, pk):
    """
    Allows assistants or managers to add a direct post-intake clarification note attached to a product.
    Immediately saves as RESOLVED with is_direct_note=True without altering product lifecycle status.
    """
    if request.method != "POST":
        return redirect("inventory:product_detail", pk=pk)

    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    if product.is_deleted and not is_manager(request.user, organization=org):
        messages.warning(request, _("This product has been moved to trash and is not accessible."))
        return redirect("inventory:dashboard")

    form = ProductDirectClarificationForm(request.POST)
    if form.is_valid():
        category = form.cleaned_data["category"]
        note_text = form.cleaned_data["note"]

        ProductClarification.objects.create(
            product=product,
            category=category,
            is_direct_note=True,
            question=str(_("Direct Note")),
            answer=note_text,
            asked_by=request.user,
            answered_by=request.user,
            status=ClarificationStatus.RESOLVED,
            answered_at=timezone.now(),
        )
        messages.success(request, _("Clarification note added successfully."))
    else:
        messages.error(request, _("Please provide a valid category and note text."))

    return redirect(f"{reverse('inventory:product_detail', kwargs={'pk': pk})}#clarifications-section")


@login_required
def product_add_clarification_view(request, pk):
    """
    Allows managers to post a structured clarification question attached to a product.
    Immediately updates product status to AWAITING_INFO.
    """
    org = _get_request_org(request)
    if not is_manager(request.user, organization=org):
        messages.error(request, _("Manager privileges required to ask clarifications."))
        return redirect("inventory:product_detail", pk=pk)

    if request.method != "POST":
        return redirect("inventory:product_detail", pk=pk)

    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    if denied := _require_feature(request, org, "team_assistants", _("Asking assistant doubts requires a Team plan.")):
        return denied
    form = ProductClarificationForm(request.POST)
    if form.is_valid():
        clarification = form.save(commit=False)
        clarification.product = product
        clarification.asked_by = request.user
        clarification.status = ClarificationStatus.PENDING
        clarification.save()

        # Transition product status to Awaiting Info
        if product.status != ProductStatus.AWAITING_INFO and product.status != ProductStatus.SOLD:
            product.status = ProductStatus.AWAITING_INFO
            product.save(update_fields=["status"])

        messages.success(request, _("Clarification question sent to assistant."))
    else:
        messages.error(request, _("Please provide a valid question and category."))

    return redirect("inventory:product_detail", pk=pk)


@login_required
def product_answer_clarification_view(request, pk, clarification_pk):
    """
    Allows assistants (or managers) to provide an answer to a pending clarification question.
    When all pending questions on the product are resolved, auto-transitions status to READY.
    """
    if request.method != "POST":
        return redirect("inventory:product_detail", pk=pk)

    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    if product.is_deleted and not is_manager(request.user, organization=org):
        messages.warning(request, _("This product has been moved to trash and is not accessible."))
        return redirect("inventory:dashboard")
    clarification = get_object_or_404(ProductClarification, pk=clarification_pk, product=product)

    form = ProductClarificationAnswerForm(request.POST)
    if form.is_valid():
        answer_text = form.cleaned_data["answer"].strip()
        clarification.resolve(answer=answer_text, answered_by=request.user)

        # Check if any pending questions remain
        remaining_pending = product.clarifications.filter(status=ClarificationStatus.PENDING, is_direct_note=False).count()
        if remaining_pending == 0:
            product.refresh_from_db()
            if product.status == ProductStatus.READY:
                messages.success(request, _("All doubts resolved! Product marked as ready to publish."))
            elif product.status == ProductStatus.PRICE_PENDING:
                messages.success(request, _("All doubts resolved! Product is waiting for sale price."))
            else:
                messages.success(request, _("All doubts resolved!"))
        else:
            messages.success(request, _("Answer saved. %d doubts still pending.") % remaining_pending)
    else:
        messages.error(request, _("Please provide an answer."))

    return redirect("inventory:product_detail", pk=pk)


@login_required
def product_delete_clarification_view(request, pk, clarification_pk):
    """
    Allows managers to delete/dismiss a clarification question.
    """
    org = _get_request_org(request)
    if not is_manager(request.user, organization=org):
        messages.error(request, _("Manager privileges required to delete clarifications."))
        return redirect("inventory:product_detail", pk=pk)

    if request.method != "POST":
        return redirect("inventory:product_detail", pk=pk)

    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    clarification = get_object_or_404(ProductClarification, pk=clarification_pk, product=product)
    clarification.delete()

    # If no pending questions left, refresh product state
    remaining_pending = product.clarifications.filter(status=ClarificationStatus.PENDING, is_direct_note=False).count()
    if remaining_pending == 0:
        product.refresh_from_db()

    messages.success(request, _("Clarification removed."))
    return redirect("inventory:product_detail", pk=pk)



@login_required
def product_manage_link_view(request, pk):
    """
    Handles adding, updating, and removing marketplace links for a product.
    Restricted to managers.
    """
    org = _get_request_org(request)
    if not is_manager(request.user, organization=org):
        messages.error(request, _("Manager privileges required to manage listing links."))
        return redirect("inventory:product_detail", pk=pk)

    if request.method != "POST":
        return redirect("inventory:product_detail", pk=pk)

    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    action = request.POST.get("action", "save")
    site_id = request.POST.get("site_id")

    if action == "delete":
        link_id = request.POST.get("link_id")
        if link_id:
            ProductListingLink.objects.filter(pk=link_id, product=product).delete()
            messages.success(request, _("Marketplace link removed successfully."))
        elif site_id:
            ProductListingLink.objects.filter(site_id=site_id, product=product).delete()
            messages.success(request, _("Marketplace link removed successfully."))
        return redirect("inventory:product_detail", pk=pk)

    if not site_id:
        messages.error(request, _("Marketplace site identifier is required."))
        return redirect("inventory:product_detail", pk=pk)

    site = get_object_or_404(MarketplaceSite, pk=site_id)
    raw_url = request.POST.get("url", "").strip()

    if not raw_url:
        ProductListingLink.objects.filter(product=product, site=site).delete()
        messages.success(request, _("Marketplace link cleared."))
        return redirect("inventory:product_detail", pk=pk)

    validator = URLValidator(schemes=["http", "https"])
    try:
        validator(raw_url)
    except ValidationError:
        messages.error(request, _("Please provide a valid URL starting with http:// or https://."))
        return redirect("inventory:product_detail", pk=pk)

    ProductListingLink.objects.update_or_create(
        product=product,
        site=site,
        defaults={"url": raw_url, "is_active": True},
    )
    messages.success(
        request,
        _("Link for %(site)s saved successfully.") % {"site": site.name},
    )
    return redirect("inventory:product_detail", pk=pk)


@login_required
def product_download_zip_view(request, pk):
    """
    Packages all product photos into an in-memory ZIP archive and streams it for download.
    """
    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org).prefetch_related("images"), pk=pk)
    if product.is_deleted and not is_manager(request.user, organization=org):
        messages.warning(request, _("This product has been moved to trash and is not accessible."))
        return redirect("inventory:dashboard")
    images = product.images.all()

    if not images.exists():
        messages.warning(request, _("This product has no photos to download."))
        return redirect("inventory:product_detail", pk=pk)

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for idx, img_obj in enumerate(images, start=1):
            try:
                with img_obj.image.open("rb") as f:
                    file_content = f.read()
                    archive_filename = f"product_{product.id}_img_{idx}.webp"
                    zip_file.writestr(archive_filename, file_content)
            except Exception:
                # Log or skip missing file
                continue

    zip_buffer.seek(0)
    response = HttpResponse(zip_buffer.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="product_{product.id}_photos.zip"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@manager_required
def product_soft_delete_view(request, pk):
    """
    Moves a product to the trash (soft-delete), hiding it from default catalog views.
    Restricted to managers; requires POST.
    """
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    product.soft_delete(user=request.user)
    messages.success(request, _("Product successfully moved to trash."))
    return redirect(f"{reverse('inventory:dashboard')}?status=erased")


@manager_required
def product_restore_view(request, pk):
    """
    Restores a soft-deleted product from trash back to the active catalog in its previous status.
    Restricted to managers; requires POST.
    """
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    if product.is_deleted and not product.is_sold and product.status != ProductStatus.SOLD:
        try:
            with transaction.atomic():
                check_product_quota(org, lock=True)
                product.restore(user=request.user)
        except QuotaExceededError as exc:
            return _entitlement_denied_response(request, exc, status_code=402, code="quota_exceeded")
    else:
        product.restore(user=request.user)
    messages.success(request, _("Product successfully restored to catalog."))
    return redirect("inventory:product_detail", pk=pk)


@manager_required
def product_permanent_delete_view(request, pk):
    """
    Permanently purges a soft-deleted product and all attached media from cloud storage.
    Restricted to managers; requires POST.
    """
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org).prefetch_related("images"), pk=pk)
    if not product.is_deleted:
        messages.error(request, _("Cannot permanently delete an active product. Move to trash first."))
        return redirect("inventory:product_detail", pk=pk)

    title = product.display_title
    res = purge_product_and_media(product, user=request.user)
    messages.success(
        request,
        _("Product '%(title)s' and %(images)d photo(s) permanently deleted from cloud storage.")
        % {"title": title, "images": res.get("images_purged", 0)},
    )
    return redirect(f"{reverse('inventory:dashboard')}?status=erased")


@manager_required
def dashboard_empty_trash_view(request):
    """
    Purges soft-deleted products from trash and their media files from cloud storage.
    Supports mode='expired' (older than TRASH_RETENTION_DAYS) or mode='all'.
    Restricted to managers; requires POST.
    """
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    org = _get_request_org(request)
    mode = request.POST.get("mode", "expired").strip().lower()
    if mode == "all":
        res = empty_all_trash(user=request.user, organization=org)
        messages.success(
            request,
            _("Trash emptied: %(count)d product(s) and %(images)d photo(s) permanently deleted from cloud storage.")
            % {"count": res.get("purged_count", 0), "images": res.get("purged_images", 0)},
        )
    else:
        res = purge_expired_trash(user=request.user, organization=org)
        retention_days = res.get("retention_days", 30)
        messages.success(
            request,
            _(
                "Expired trash emptied: %(count)d product(s) older than %(days)d days and %(images)d photo(s) permanently deleted."
            )
            % {
                "count": res.get("purged_count", 0),
                "days": retention_days,
                "images": res.get("purged_images", 0),
            },
        )
    return redirect(f"{reverse('inventory:dashboard')}?status=erased")


@manager_required
def generate_ai_view(request, pk):
    """
    Triggers Gemini AI listing generation for a product, updating ai_title and ai_description
    while strictly preserving the assistant's original raw_note.
    Passes the active session language to ensure localized copy.
    """
    if request.method != "POST":
        return redirect("inventory:product_detail", pk=pk)

    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org).prefetch_related("images"), pk=pk)
    if _is_ai_rate_limited(request.user.pk):
        messages.error(request, _("Too many AI requests. Please wait a moment and try again."))
        return redirect("inventory:product_detail", pk=pk)

    use_web_search = request.POST.get("use_web_search", "").strip().lower() in ("1", "true", "on", "yes")
    if use_web_search and not has_feature(org, "ai_web_search"):
        return _entitlement_denied_response(
            request,
            _("AI Web Research is a Pro feature not enabled on your current plan."),
            status_code=403,
            code="feature_disabled",
        )

    action_key = "web_search_research" if use_web_search else "copywriting"
    try:
        cost, _bal = consume_credits(org, action_key, user=request.user, product=product)
    except InsufficientCreditsError as exc:
        return _entitlement_denied_response(request, exc, status_code=402, code="insufficient_credits")

    try:
        from .services.ai_service import (
            AIServiceError,
            generate_product_listing,
            infer_taxonomy_heuristically,
        )

        active_language = get_language() or "en"
        search_hint = request.POST.get("search_hint", "").strip()[:200] if use_web_search else ""
        listing_data = generate_product_listing(
            product,
            language=active_language,
            use_web_search=use_web_search,
            search_hint=search_hint,
            user=request.user,
            organization=org,
            run_stage1_check=has_feature(org, "initial_policy_check"),
        )

        product.ai_title = (listing_data.get("title") or "").strip()[:255]
        product.ai_description = (listing_data.get("description") or "").strip()

        cat_slug = (listing_data.get("category_slug") or "").strip()
        cond_code = (listing_data.get("condition") or "").strip()
        if not cat_slug or not cond_code:
            fallback_cat, fallback_cond = infer_taxonomy_heuristically(
                f"{product.ai_title} {product.ai_description} {product.raw_note}"
            )
            cat_slug = cat_slug or fallback_cat
            cond_code = cond_code or fallback_cond

        update_fields = ["ai_title", "ai_description", "updated_at"]
        if cat_slug:
            matched_cat = Category.objects.filter(slug=cat_slug).first()
            if matched_cat:
                product.category = matched_cat
                update_fields.append("category")
        if cond_code and cond_code in dict(ProductCondition.choices):
            product.condition = cond_code
            update_fields.append("condition")

        if has_feature(org, "ai_pricing"):
            est_retail = listing_data.get("estimated_retail_price")
            if est_retail is not None:
                product.estimated_retail_price = Decimal(f"{float(est_retail):.2f}")
                update_fields.append("estimated_retail_price")

            est_resale = listing_data.get("estimated_resale_price")
            if est_resale is not None:
                product.estimated_resale_price = Decimal(f"{float(est_resale):.2f}")
                update_fields.append("estimated_resale_price")

        research_data = listing_data.get("research_data")
        if isinstance(research_data, dict) and research_data:
            product.ai_research_data = research_data
            update_fields.append("ai_research_data")

        refreshed_keywords = sanitize_policy_keywords(listing_data.get("policy_keywords"))
        if refreshed_keywords:
            product.ai_policy_keywords = refreshed_keywords
            update_fields.append("ai_policy_keywords")

        compliance_data = listing_data.get("compliance")
        if isinstance(compliance_data, dict):
            update_fields = product.apply_compliance_result(compliance_data, commit=False, update_fields=update_fields)
            product.save(skip_auto_compliance=True, update_fields=update_fields)
        else:
            product.save(update_fields=update_fields)

        if use_web_search and listing_data.get("web_search_fallback") and cost > 0:
            copy_cost = get_action_credit_cost(org, "copywriting")
            if cost > copy_cost:
                refund_credits(
                    org,
                    cost - copy_cost,
                    user=request.user,
                    product=product,
                    reason="web_search_fallback",
                )

        if listing_data.get("web_search_fallback"):
            messages.warning(
                request,
                _("Web search was temporarily unavailable; AI listing was generated using standard photo analysis."),
            )
        elif use_web_search:
            messages.success(request, _("AI listing successfully generated with live web research!"))
        else:
            messages.success(request, _("AI listing successfully generated from photos and notes!"))
    except AIServiceError as e:
        if cost > 0:
            refund_credits(org, cost, user=request.user, product=product, reason=str(e))
        messages.error(request, str(e))
    except Exception as exc:
        if cost > 0:
            refund_credits(org, cost, user=request.user, product=product, reason=str(exc))
        messages.error(request, _("Unexpected error during AI generation: %(error)s") % {"error": exc})

    return redirect("inventory:product_detail", pk=pk)


@login_required
@manager_required
@require_POST
def product_verify_compliance_view(request, pk):
    """
    On-demand Manager endpoint running Stage 1 local filter + targeted Stage 2 verification
    using ONLY the top-3 matched policy clauses without overwriting custom listing text.
    """
    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    if not has_feature(org, "ai_policy_analyzer"):
        return _entitlement_denied_response(
            request,
            _("AI Policy Analyzer is a Pro feature not enabled on your current plan."),
            status_code=403,
            code="feature_disabled",
        )
    if _is_ai_rate_limited(request.user.pk):
        return _entitlement_denied_response(
            request,
            _("Too many AI requests. Please wait a moment and try again."),
            status_code=429,
            code="rate_limited",
        )
    try:
        cost, _bal = consume_credits(org, "verify_compliance", user=request.user, product=product)
    except InsufficientCreditsError as exc:
        return _entitlement_denied_response(request, exc, status_code=402, code="insufficient_credits")

    active_language = get_language() or "es"
    try:
        result = verify_product_compliance_ai(
            product,
            language=active_language,
            user=request.user,
            organization=org,
        )
    except Exception as exc:
        if cost > 0:
            refund_credits(org, cost, user=request.user, product=product, reason=str(exc))
        messages.error(request, _("ClauseGuard verification failed: %(error)s") % {"error": exc})
        return redirect(f"{reverse('inventory:product_detail', kwargs={'pk': pk})}#clauseGuardCard")

    product.apply_compliance_result(result, commit=True, update_fields=["updated_at"])

    telemetry = (product.compliance_report or {}).get("telemetry") or {}
    if request.user.is_superuser:
        saved_pct = telemetry.get("tokens_saved_percent", 100.0)
        success_msg = _(
            "ClauseGuard check completed: %(status)s (Risk %(score)s/100 · %(saved)s%% tokens saved)."
        ) % {
            "status": product.get_compliance_status_display(),
            "score": product.compliance_risk_score,
            "saved": saved_pct,
        }
    else:
        success_msg = _("ClauseGuard check completed: %(status)s (Risk %(score)s/100).") % {
            "status": product.get_compliance_status_display(),
            "score": product.compliance_risk_score,
        }
    messages.success(request, success_msg)
    return redirect(f"{reverse('inventory:product_detail', kwargs={'pk': pk})}#clauseGuardCard")


def manifest_view(request):
    """
    Serves the W3C Web App Manifest (/manifest.json) for PWA installation.
    """
    manifest_data = {
        "id": "/dashboard/",
        "name": "Rápido Pack — Inventory & AI Staging",
        "short_name": "Rápido Pack",
        "description": str(_("Mobile intake & AI staging workspace for second-hand inventory.")),
        "start_url": "/dashboard/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": "#F7FAFC",
        "theme_color": "#0D1B3E",
        "icons": [
            {
                "src": "/static/inventory/icons/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/static/inventory/icons/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "maskable",
            },
            {
                "src": "/static/inventory/icons/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/static/inventory/icons/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "shortcuts": [
            {
                "name": str(_("New Intake")),
                "short_name": str(_("Intake")),
                "url": "/intake/",
                "icons": [{"src": "/static/inventory/icons/icon-192.png", "sizes": "192x192"}],
            },
            {
                "name": str(_("Catalog Dashboard")),
                "short_name": str(_("Dashboard")),
                "url": "/dashboard/",
                "icons": [{"src": "/static/inventory/icons/icon-192.png", "sizes": "192x192"}],
            },
            {
                "name": str(_("Pending Doubts")),
                "short_name": str(_("Doubts")),
                "url": "/dashboard/?status=awaiting_info",
                "icons": [{"src": "/static/inventory/icons/icon-192.png", "sizes": "192x192"}],
            },
        ],
    }
    return JsonResponse(manifest_data, content_type="application/manifest+json")


def service_worker_view(request):
    """
    Serves the root Service Worker (/sw.js) with root scope permission and zero caching.
    Uses render_to_string without RequestContext so serving static SW JS incurs zero DB queries.
    """
    response = HttpResponse(
        render_to_string("inventory/sw.js"),
        content_type="application/javascript",
    )
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


def _push_feature_denied_response(request):
    """Return HTTP 403 JSON response if the user's organization lacks `push_notifications`."""
    from .middleware import resolve_user_organization
    from .services.entitlements_service import has_feature

    org = getattr(request, "organization", None)
    if org is None:
        org, _membership = resolve_user_organization(request.user)
    if org is None or not has_feature(org, "push_notifications"):
        return JsonResponse(
            {
                "error": _("Push notifications are not enabled on your current plan."),
                "feature": "push_notifications",
            },
            status=403,
        )
    return None


@login_required
def push_subscribe_view(request):
    """
    Registers or updates an authenticated user's browser PushSubscription.
    """
    if request.method != "POST":
        return JsonResponse({"error": _("Method not allowed.")}, status=405)

    denied = _push_feature_denied_response(request)
    if denied is not None:
        return denied

    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": _("Invalid JSON payload.")}, status=400)

    endpoint = (data.get("endpoint") or "").strip()
    keys = data.get("keys") if isinstance(data.get("keys"), dict) else {}
    p256dh = (keys.get("p256dh") or data.get("p256dh") or "").strip()
    auth = (keys.get("auth") or data.get("auth") or "").strip()

    if not endpoint or not p256dh or not auth:
        return JsonResponse(
            {"error": _("Missing required push subscription fields (endpoint, p256dh, auth).")},
            status=400,
        )

    validator = URLValidator(schemes=["http", "https"])
    try:
        validator(endpoint)
    except ValidationError:
        return JsonResponse({"error": _("Invalid push endpoint URL.")}, status=400)

    user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:500]
    subscription, _created = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "user": request.user,
            "p256dh": p256dh,
            "auth": auth,
            "user_agent": user_agent,
            "is_active": True,
        },
    )
    return JsonResponse({"status": "subscribed", "id": subscription.pk})


@login_required
def push_unsubscribe_view(request):
    """
    Removes an authenticated user's browser PushSubscription by endpoint (or all for user if omitted).
    """
    if request.method != "POST":
        return JsonResponse({"error": _("Method not allowed.")}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        data = {}

    endpoint = (data.get("endpoint") or "").strip()
    qs = PushSubscription.objects.filter(user=request.user)
    if endpoint:
        qs = qs.filter(endpoint=endpoint)
    deleted_count, _details = qs.delete()
    return JsonResponse({"status": "unsubscribed", "deleted": deleted_count})


@login_required
def push_test_view(request):
    """
    Sends a self-test Web Push notification to all active subscriptions of the authenticated user.
    """
    if request.method != "POST":
        return JsonResponse({"error": _("Method not allowed.")}, status=405)

    denied = _push_feature_denied_response(request)
    if denied is not None:
        return denied

    from .services.push_service import is_push_configured, send_push_to_user

    if not is_push_configured():
        return JsonResponse(
            {"error": _("Web Push VAPID keys are not configured.")},
            status=503,
        )

    sent_count = send_push_to_user(
        user=request.user,
        title=str(_("🔔 Rápido Pack Test Alert")),
        body=str(_("Push notifications are working on this device!")),
        url=str(reverse_lazy("inventory:dashboard")),
        tag="2ndhand-test-push",
    )
    return JsonResponse({"status": "ok", "sent": sent_count})

@login_required
@manager_required
@require_POST
def product_reorder_images_view(request, pk):
    """
    Allows managers to reorder existing product images.
    Payload: JSON { "image_ids": [id1, id2, ...] } or form-data image_ids.
    Validates that all image IDs belong to the product and updates their order in a single atomic transaction.
    """
    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)

    try:
        if request.content_type == "application/json" or (request.body and request.body.startswith(b"{")):
            data = json.loads(request.body.decode("utf-8"))
            image_ids = data.get("image_ids", [])
        else:
            image_ids = request.POST.getlist("image_ids")
            if not image_ids and "image_ids[]" in request.POST:
                image_ids = request.POST.getlist("image_ids[]")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"success": False, "error": _("Invalid JSON payload.")}, status=400)

    if not isinstance(image_ids, list) or not image_ids:
        return JsonResponse({"success": False, "error": _("No image IDs provided.")}, status=400)

    try:
        image_ids = [int(i) for i in image_ids]
    except (ValueError, TypeError):
        return JsonResponse({"success": False, "error": _("Image IDs must be integers.")}, status=400)

    # Verify that all image_ids belong to this product and length matches
    existing_images = list(product.images.all())
    existing_ids = {img.id for img in existing_images}

    if set(image_ids) != existing_ids or len(image_ids) != len(existing_images):
        return JsonResponse(
            {"success": False, "error": _("Provided image IDs do not match the product's images.")},
            status=400,
        )

    initial_primary = product.images.order_by("order", "id").first()
    initial_primary_id = initial_primary.id if initial_primary else None

    # Update order atomically
    with transaction.atomic():
        for order_idx, img_id in enumerate(image_ids):
            ProductImage.objects.filter(id=img_id, product=product).update(order=order_idx)

        if image_ids and image_ids[0] != initial_primary_id:
            product.add_platform_sync_reasons(
                PlatformSyncReason.PHOTOS,
                user=request.user,
                commit=True,
            )

    # Return updated list and new primary image url
    primary_image = product.images.order_by("order", "id").first()
    primary_image_url = primary_image.image.url if primary_image else None

    return JsonResponse({
        "success": True,
        "reordered_ids": image_ids,
        "primary_image_url": primary_image_url,
    })

@login_required
@manager_required
@require_POST
def product_upload_images_view(request, pk):
    """
    Allows managers to upload additional photos for an existing product.
    Enforces maximum of 10 photos total, processes images into WebP,
    and flags needs_platform_sync = True if product is published.
    """
    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    files = request.FILES.getlist("images")
    if not files:
        messages.error(request, _("Please select at least one photo to upload."))
        return redirect("inventory:product_detail", pk=pk)

    max_photos = get_limit(org, "max_photos_per_product") or MAX_IMAGES_PER_PRODUCT
    current_count = product.images.count()
    if current_count + len(files) > max_photos:
        msg = (
            _("Cannot upload %(new)d photo(s). Product already has %(current)d photo(s) (maximum is %(max)d).")
            % {"new": len(files), "current": current_count, "max": max_photos}
        )
        if max_photos < MAX_IMAGES_PER_PRODUCT:
            return _entitlement_denied_response(request, msg, status_code=402, code="quota_exceeded")
        messages.error(request, msg)
        return redirect("inventory:product_detail", pk=pk)

    try:
        with transaction.atomic():
            max_order = product.images.aggregate(m=Max("order"))["m"]
            start_order = 0 if max_order is None else max_order + 1
            for idx, uploaded_file in enumerate(files):
                webp_file = process_and_convert_to_webp(uploaded_file)
                ProductImage.objects.create(
                    product=product,
                    image=webp_file,
                    order=start_order + idx,
                )

            if files:
                product.add_platform_sync_reasons(
                    PlatformSyncReason.PHOTOS,
                    user=request.user,
                    commit=True,
                )

        messages.success(
            request,
            _("Successfully added %(count)d photo(s).") % {"count": len(files)},
        )
    except ValidationError as ve:
        messages.error(request, str(ve.message if hasattr(ve, "message") else ve))
    except Exception as exc:
        messages.error(request, _("Error processing uploaded photos: %(error)s") % {"error": str(exc)})

    return redirect("inventory:product_detail", pk=pk)


@login_required
@manager_required
@require_POST
def product_delete_image_view(request, pk, image_id):
    """
    Allows managers to delete a specific photo from a product.
    Requires at least 1 photo to remain.
    Reindexes remaining photos to maintain clean order indexing (0, 1, 2...).
    If the product is published, flags needs_platform_sync = True.
    """
    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    image = get_object_or_404(ProductImage, id=image_id, product=product)

    if product.images.count() <= 1:
        messages.error(
            request,
            _("Cannot delete the only photo. Each product must have at least one photo."),
        )
        return redirect("inventory:product_detail", pk=pk)

    with transaction.atomic():
        image.delete()

        # Re-index remaining images
        remaining_images = product.images.order_by("order", "id")
        for idx, img in enumerate(remaining_images):
            if img.order != idx:
                ProductImage.objects.filter(id=img.id).update(order=idx)

        product.add_platform_sync_reasons(
            PlatformSyncReason.PHOTOS,
            user=request.user,
            commit=True,
        )

    messages.success(request, _("Photo deleted successfully."))
    return redirect("inventory:product_detail", pk=pk)


@login_required
@manager_required
@require_POST
def product_edit_image_view(request, pk, image_id):
    """
    Allows managers to crop and rotate an existing photo on a product.
    Accepts multipart/form-data with an 'image' file, processes it into WebP,
    replaces the file in image_obj, and flags needs_platform_sync = True if published.
    Returns JSON response with success status and new image URL.
    """
    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    image_obj = get_object_or_404(ProductImage, id=image_id, product=product)

    uploaded_file = request.FILES.get("image")
    if not uploaded_file:
        return JsonResponse({"success": False, "error": _("No image file provided.")}, status=400)

    try:
        webp_file = process_and_convert_to_webp(uploaded_file)
        old_image_name = image_obj.image.name if image_obj.image else None
        image_obj.image.save(webp_file.name, webp_file, save=True)
        if old_image_name and old_image_name != image_obj.image.name:
            try:
                from django.core.files.storage import default_storage

                default_storage.delete(old_image_name)
            except Exception:
                pass

        product.add_platform_sync_reasons(
            PlatformSyncReason.PHOTOS,
            user=request.user,
            commit=True,
        )

        primary_id = product.primary_image.id if product.primary_image else None
        return JsonResponse({
            "success": True,
            "image_id": image_obj.id,
            "image_url": image_obj.image.url,
            "is_primary": (primary_id == image_obj.id),
        })
    except ValidationError as ve:
        return JsonResponse({"success": False, "error": str(ve.message if hasattr(ve, "message") else ve)}, status=400)
    except Exception as exc:
        return JsonResponse({"success": False, "error": str(exc)}, status=500)


@login_required
@manager_required
@require_POST
def product_mark_platform_synced_view(request, pk):
    """
    Allows managers to mark a published product's external listings as synchronized.
    Clears needs_platform_sync and records an audit log entry.
    """
    org = _get_request_org(request)
    product = get_object_or_404(Product.objects.for_organization(org), pk=pk)
    product.mark_platform_synced(user=request.user)
    messages.success(request, _("Platforms marked as updated successfully."))
    return redirect("inventory:product_detail", pk=pk)


def _build_pallets_hub_context(request, pallet_form=None, provider_form=None, active_tab=None, organization=None):
    org = organization or _get_request_org(request)
    if pallet_form is None:
        max_number = Pallet.objects.filter(organization=org).aggregate(Max("number"))["number__max"] or 0
        pallet_form = PalletForm(
            initial={
                "number": max_number + 1,
                "received_date": timezone.localdate(),
            },
            organization=org,
        )
    if provider_form is None:
        provider_form = ProviderForm(
            initial={"is_active": True},
            auto_id="id_provider_%s",
            organization=org,
        )

    resolved_tab = active_tab or request.GET.get("tab", "pallets").strip().lower()
    if resolved_tab not in ("pallets", "providers"):
        resolved_tab = "pallets"

    pallets = get_pallets_with_stats(organization=org)
    providers_stats = get_providers_with_roi_stats(organization=org)
    return {
        "form": pallet_form,
        "provider_form": provider_form,
        "pallets": pallets,
        "providers_stats": providers_stats,
        "active_tab": resolved_tab,
        "can_manage": True,
    }


_PALLETS_PRO_MSG = _("Pallets & Providers ROI Hub is a Pro feature not enabled on your current plan.")


@login_required
@manager_required
def pallets_view(request):
    """
    Unified Manager hub for listing and creating liquidation pallets and origin providers.
    """
    org = _get_request_org(request)
    if denied := _require_feature(request, org, "inventory_pallets", _PALLETS_PRO_MSG):
        return denied
    pallet_form = None
    if request.method == "POST":
        pallet_form = PalletForm(request.POST, organization=org)
        if pallet_form.is_valid():
            pallet = pallet_form.save(commit=False)
            pallet.organization = org
            pallet.created_by = request.user
            pallet.save()
            messages.success(request, _("Pallet #%(number)s created successfully.") % {"number": pallet.number})
            return redirect("inventory:pallets")

    context = _build_pallets_hub_context(request, pallet_form=pallet_form, organization=org)
    return render(request, "inventory/pallets.html", context)


@login_required
@manager_required
def pallet_edit_view(request, pk):
    """
    Manager view for editing pallet metadata, provider attribution, and financials.
    """
    org = _get_request_org(request)
    pallet = get_object_or_404(Pallet, pk=pk, organization=org)
    if denied := _require_feature(request, org, "inventory_pallets", _PALLETS_PRO_MSG):
        return denied

    if request.method == "POST":
        form = PalletForm(request.POST, instance=pallet, organization=org)
        if form.is_valid():
            form.save()
            messages.success(request, _("Pallet #%(number)s updated successfully.") % {"number": pallet.number})
            return redirect("inventory:pallets")
    else:
        form = PalletForm(instance=pallet, organization=org)

    context = {
        "form": form,
        "pallet": pallet,
        "can_manage": True,
    }
    return render(request, "inventory/pallet_edit.html", context)


@login_required
@manager_required
@require_POST
def pallet_delete_view(request, pk):
    """
    Manager endpoint to delete a pallet.
    Products associated with the pallet have their pallet foreign key set to NULL.
    """
    org = _get_request_org(request)
    pallet = get_object_or_404(Pallet, pk=pk, organization=org)
    if denied := _require_feature(request, org, "inventory_pallets", _PALLETS_PRO_MSG):
        return denied
    number = pallet.number
    pallet.delete()
    messages.success(request, _("Pallet #%(number)s deleted.") % {"number": number})
    return redirect("inventory:pallets")


@login_required
@manager_required
@require_POST
def provider_create_view(request):
    """
    Manager endpoint to create a commercial origin provider from the Pallets & Providers Hub.
    """
    org = _get_request_org(request)
    if denied := _require_feature(request, org, "inventory_pallets", _PALLETS_PRO_MSG):
        return denied
    provider_form = ProviderForm(request.POST, auto_id="id_provider_%s", organization=org)
    if provider_form.is_valid():
        provider = provider_form.save(commit=False)
        provider.organization = org
        provider.created_by = request.user
        provider.save()
        messages.success(request, _("Provider '%(name)s' created successfully.") % {"name": provider.name})
        return redirect(f"{reverse('inventory:pallets')}?tab=providers")

    context = _build_pallets_hub_context(
        request,
        provider_form=provider_form,
        active_tab="providers",
        organization=org,
    )
    return render(request, "inventory/pallets.html", context)


@login_required
@manager_required
def provider_edit_view(request, pk):
    """
    Manager view for editing provider metadata, origin classification, and active state.
    """
    org = _get_request_org(request)
    provider = get_object_or_404(Provider, pk=pk, organization=org)
    if denied := _require_feature(request, org, "inventory_pallets", _PALLETS_PRO_MSG):
        return denied

    if request.method == "POST":
        form = ProviderForm(request.POST, instance=provider, organization=org)
        if form.is_valid():
            form.save()
            messages.success(request, _("Provider '%(name)s' updated successfully.") % {"name": provider.name})
            return redirect(f"{reverse('inventory:pallets')}?tab=providers")
    else:
        form = ProviderForm(instance=provider, organization=org)

    context = {
        "form": form,
        "provider": provider,
        "pallets_count": provider.pallets.count(),
        "products_count": provider.products.filter(is_deleted=False).count(),
        "can_manage": True,
    }
    return render(request, "inventory/provider_edit.html", context)


@login_required
@manager_required
@require_POST
def provider_delete_view(request, pk):
    """
    Manager endpoint to delete a provider.
    Associated pallets and products remain intact with provider set to NULL.
    """
    org = _get_request_org(request)
    provider = get_object_or_404(Provider, pk=pk, organization=org)
    if denied := _require_feature(request, org, "inventory_pallets", _PALLETS_PRO_MSG):
        return denied
    name = provider.name
    provider.delete()
    messages.success(request, _("Provider '%(name)s' deleted.") % {"name": name})
    return redirect(f"{reverse('inventory:pallets')}?tab=providers")


