from functools import update_wrapper

from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import GroupAdmin
from django.contrib.auth.admin import UserAdmin as DefaultUserAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, URLField
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .forms import TurnstileAdminAuthenticationForm
from .models import (
    AICreditLedger,
    AIPromptConfiguration,
    BackupStatus,
    BackupTriggerType,
    Category,
    ComplianceVerdict,
    DatabaseBackupLog,
    FeatureDemandEvent,
    FeedbackStatus,
    IntakeBatchSession,
    MarketplaceSite,
    Organization,
    OrganizationFeatureOverride,
    OrganizationMembership,
    Pallet,
    Plan,
    PlatformAnalyticsSettings,
    PolicyClause,
    PolicySeverity,
    Product,
    ProductClarification,
    ProductImage,
    ProductListingLink,
    ProductStatus,
    ProductStatusLog,
    PromptAbuseLog,
    Provider,
    PushSubscription,
    SaleChannelType,
    StorefrontConfiguration,
    StripeWebhookEvent,
    SubscriberFeedback,
    Subscription,
    TrialRedemption,
    UserProfile,
)
from .permissions import ROLE_ASSISTANT, ROLE_MANAGER, is_assistant, is_manager
from .services.backup_service import backup_database
from .services.compliance_service import fetch_available_gemini_models

User = get_user_model()

# Adopt Django 6.0's HTTPS default for forms.URLField explicitly to avoid
# RemovedInDjango60Warning without using the deprecated transitional setting.
URLFIELD_HTTPS_OVERRIDES = {
    URLField: {"assume_scheme": "https"},
}


class ManagerAdminSite(admin.AdminSite):
    site_header = _("Rápido Pack - Administration")
    site_title = _("Rápido Pack Admin")
    index_title = _("Store Administration & User Management")
    login_form = TurnstileAdminAuthenticationForm

    def login(self, request, extra_context=None):
        from .services.turnstile_service import get_turnstile_template_context

        extra_context = extra_context or {}
        extra_context.update(get_turnstile_template_context())
        return super().login(request, extra_context=extra_context)

    def each_context(self, request):
        context = super().each_context(request)
        if request.user and request.user.is_authenticated and is_manager(request.user):
            try:
                latest_backup = DatabaseBackupLog.objects.order_by("-created_at").first()
                if latest_backup and latest_backup.status == BackupStatus.FAILED:
                    context["latest_backup_failed"] = True
                    context["latest_backup_error"] = latest_backup.error_message
                    context["latest_backup_date"] = latest_backup.created_at
            except Exception:
                pass
        return context

    def has_permission(self, request):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or not user.is_active:
            return False
        return bool(
            user.is_superuser
            or user.is_staff
            or user.groups.filter(name=ROLE_MANAGER).exists()
        )

    def admin_view(self, view, cacheable=False):
        parent_func = super().admin_view(view, cacheable=cacheable)

        def inner(request, *args, **kwargs):
            if not self.has_permission(request):
                if request.user.is_authenticated:
                    raise PermissionDenied(_("Manager privileges required to access administration."))
            return parent_func(request, *args, **kwargs)

        return update_wrapper(inner, view)



# Global admin_site instance
admin_site = ManagerAdminSite(name="admin")
admin.site = admin_site
manager_admin_site = admin_site


class RoleListFilter(admin.SimpleListFilter):
    title = _("Role")
    parameter_name = "role"

    def lookups(self, request, model_admin):
        return [
            ("superuser", _("Superuser")),
            ("manager", _("Manager")),
            ("assistant", _("Assistant")),
        ]

    def queryset(self, request, queryset):
        if self.value() == "superuser":
            return queryset.filter(is_superuser=True)
        if self.value() == "manager":
            return queryset.filter(
                Q(is_superuser=True) | Q(is_staff=True) | Q(groups__name=ROLE_MANAGER)
            ).distinct()
        if self.value() == "assistant":
            return (
                queryset.filter(groups__name=ROLE_ASSISTANT, is_superuser=False, is_staff=False)
                .exclude(groups__name=ROLE_MANAGER)
                .distinct()
            )
        return queryset


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    fk_name = "user"
    fields = ("phone", "pending_email", "pending_email_requested_at")
    readonly_fields = ("pending_email_requested_at",)
    verbose_name_plural = _("Contact Phone & Verification")


@admin.register(User, site=admin_site)
class CustomUserAdmin(DefaultUserAdmin):
    inlines = (UserProfileInline,)
    list_display = (
        "username",
        "email",
        "phone_display",
        "role_badge",
        "cataloged_items_count",
        "is_active",
        "date_joined",
    )
    list_filter = (RoleListFilter, "is_active", "date_joined")
    actions = ["make_assistant", "make_manager", "deactivate_users", "activate_users"]

    @admin.display(description=_("Phone"))
    def phone_display(self, obj):
        profile = getattr(obj, "profile", None)
        return (profile.phone if profile and profile.phone else "—")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        if not (request.user and request.user.is_active and is_manager(request.user)):
            return False
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False
        return True

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        if not (request.user and request.user.is_active and is_manager(request.user)):
            return False
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False
        return True

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            for field_name in ("is_superuser", "user_permissions"):
                if field_name not in readonly:
                    readonly.append(field_name)
        return tuple(readonly)

    def save_model(self, request, obj, form, change):
        from .services.user_credentials_service import sync_admin_user_profile_after_email_save

        existing = None
        if change and obj.pk:
            existing = User.objects.filter(pk=obj.pk).values("is_superuser", "email", "username").first()

        if not request.user.is_superuser:
            if existing is not None:
                obj.is_superuser = bool(existing["is_superuser"])
            else:
                obj.is_superuser = False

        old_email = (existing["email"] if existing else "") or ""
        old_username = (existing["username"] if existing else "") or ""
        if obj.email:
            obj.email = obj.email.strip().lower()

        if (
            existing is not None
            and old_email
            and old_username.strip().lower() == old_email.strip().lower()
            and (obj.username or "").strip().lower() == old_username.strip().lower()
            and obj.email
            and obj.email != old_email.strip().lower()
            and len(obj.email) <= 150
            and not User.objects.filter(username__iexact=obj.email).exclude(pk=obj.pk).exists()
        ):
            obj.username = obj.email

        super().save_model(request, obj, form, change)
        if existing is not None:
            form._admin_email_changed_old = old_email
            sync_admin_user_profile_after_email_save(obj, old_email=old_email)

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("profile")
        return qs.annotate(cataloged_count=Count("created_products"))

    def role_badge(self, obj):
        if obj.is_superuser:
            return format_html(
                '<span style="background-color: #f3e8ff; color: #6b21a8; font-weight: 700; '
                'padding: 2px 8px; border-radius: 9999px; font-size: 11px;">{}</span>',
                _("Superuser"),
            )
        if is_manager(obj):
            return format_html(
                '<span style="background-color: #dcfce7; color: #15803d; font-weight: 700; '
                'padding: 2px 8px; border-radius: 9999px; font-size: 11px;">{}</span>',
                _("Manager"),
            )
        if is_assistant(obj):
            return format_html(
                '<span style="background-color: #dbeafe; color: #1d4ed8; font-weight: 700; '
                'padding: 2px 8px; border-radius: 9999px; font-size: 11px;">{}</span>',
                _("Assistant"),
            )
        return format_html(
            '<span style="background-color: #f1f5f9; color: #64748b; font-weight: 600; '
            'padding: 2px 8px; border-radius: 9999px; font-size: 11px;">{}</span>',
            _("None"),
        )

    role_badge.short_description = _("Role")

    def cataloged_items_count(self, obj):
        count = getattr(obj, "cataloged_count", 0)
        if count > 0:
            url = reverse("admin:inventory_product_changelist") + f"?created_by__id__exact={obj.id}"
            return format_html('<a href="{}" style="font-weight: 600;">{}</a>', url, count)
        return "0"

    cataloged_items_count.short_description = _("Cataloged Items")
    cataloged_items_count.admin_order_field = "cataloged_count"

    def save_related(self, request, form, formsets, change):
        from .services.user_credentials_service import sync_admin_user_profile_after_email_save

        super().save_related(request, form, formsets, change)
        user = form.instance
        old_email = getattr(form, "_admin_email_changed_old", None)
        if old_email is not None:
            sync_admin_user_profile_after_email_save(user, old_email=old_email)
        if user.groups.filter(name=ROLE_MANAGER).exists() or user.is_superuser:
            if not user.is_staff:
                user.is_staff = True
                user.save(update_fields=["is_staff"])
        elif user.groups.filter(name=ROLE_ASSISTANT).exists():
            if user.is_staff and not user.is_superuser:
                user.is_staff = False
                user.save(update_fields=["is_staff"])

    @admin.action(description=_("Assign Assistant role to selected users"))
    def make_assistant(self, request, queryset):
        asst_group, _created = Group.objects.get_or_create(name=ROLE_ASSISTANT)
        mgr_group, _created2 = Group.objects.get_or_create(name=ROLE_MANAGER)
        target_qs = queryset if request.user.is_superuser else queryset.exclude(is_superuser=True)
        count = 0
        for user in target_qs:
            user.groups.remove(mgr_group)
            user.groups.add(asst_group)
            if not user.is_superuser:
                user.is_staff = False
            user.save()
            count += 1
        self.message_user(
            request,
            _("Successfully assigned Assistant role to %(count)d user(s).") % {"count": count},
        )

    @admin.action(description=_("Assign Manager role to selected users"))
    def make_manager(self, request, queryset):
        mgr_group, _created = Group.objects.get_or_create(name=ROLE_MANAGER)
        count = 0
        for user in queryset:
            user.groups.add(mgr_group)
            user.is_staff = True
            user.save()
            count += 1
        self.message_user(
            request,
            _("Successfully assigned Manager role to %(count)d user(s).") % {"count": count},
        )

    @admin.action(description=_("Deactivate selected users (Revoke access, preserve items)"))
    def deactivate_users(self, request, queryset):
        target_qs = queryset.exclude(id=request.user.id)
        if not request.user.is_superuser:
            target_qs = target_qs.exclude(is_superuser=True)
        updated = target_qs.update(is_active=False)
        self.message_user(
            request,
            _("Successfully deactivated %(count)d user(s). Access revoked while preserving product attributions.")
            % {"count": updated},
        )

    @admin.action(description=_("Activate selected users"))
    def activate_users(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(
            request,
            _("Successfully activated %(count)d user(s).") % {"count": updated},
        )

class CustomGroupAdmin(GroupAdmin):
    list_display = ("name", "user_count")

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.annotate(num_users=Count("user"))

    @admin.display(description=_("Members Count"), ordering="num_users")
    def user_count(self, obj):
        return obj.num_users

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


admin_site.register(Group, CustomGroupAdmin)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("image", "order", "image_preview", "created_at")
    readonly_fields = ("image_preview", "created_at")

    def image_preview(self, instance):
        if instance.image:
            return format_html(
                '<img src="{}" style="max-height: 80px; max-width: 120px; border-radius: 4px; object-fit: cover;" />',
                instance.image.url,
            )
        return "-"

    image_preview.short_description = _("Preview")


class ProductListingLinkInline(admin.TabularInline):
    model = ProductListingLink
    extra = 1
    formfield_overrides = URLFIELD_HTTPS_OVERRIDES
    fields = ("site", "url", "is_active", "clicks_count", "created_at", "updated_at")
    readonly_fields = ("clicks_count", "created_at", "updated_at")


def format_status_badge(status_val):
    colors = {
        "draft": ("#f1f5f9", "#475569"),
        "price_pending": ("#fef3c7", "#92400e"),
        "ready": ("#dcfce7", "#166534"),
        "published": ("#dbeafe", "#1e40af"),
        "awaiting_info": ("#fef9c3", "#854d0e"),
        "blocked": ("#ffe4e6", "#9f1239"),
        "sold": ("#f3e8ff", "#6b21a8"),
    }
    bg, fg = colors.get(status_val, ("#f1f5f9", "#334155"))
    label = dict(ProductStatus.choices).get(status_val, status_val)
    return format_html(
        '<span style="background-color: {}; color: {}; padding: 2px 8px; border-radius: 9999px; font-weight: 600; font-size: 11px; text-transform: uppercase;">{}</span>',
        bg,
        fg,
        label,
    )


class ProductClarificationInline(admin.TabularInline):
    model = ProductClarification
    extra = 0
    fields = ("category", "is_direct_note", "question", "asked_by", "answer", "answered_by", "status", "created_at", "answered_at")
    readonly_fields = ("created_at", "answered_at")


class ProductStatusLogInline(admin.TabularInline):
    model = ProductStatusLog
    extra = 0
    can_delete = False
    fields = ("created_at", "from_status_badge", "to_status_badge", "changed_by", "trigger", "notes")
    readonly_fields = ("created_at", "from_status_badge", "to_status_badge", "changed_by", "trigger", "notes")

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def from_status_badge(self, instance):
        if not instance.from_status:
            return format_html('<span style="color: #64748b; font-style: italic;">{}</span>', _("New"))
        return format_status_badge(instance.from_status)

    from_status_badge.short_description = _("From Status")

    def to_status_badge(self, instance):
        return format_status_badge(instance.to_status)

    to_status_badge.short_description = _("To Status")


@admin.register(Product, site=admin_site)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "organization",
        "display_title",
        "category",
        "provider",
        "pallet",
        "condition",
        "status",
        "compliance_badge_col",
        "needs_platform_sync_col",
        "acquisition_cost_display",
        "sale_price_display",
        "estimated_resale_price_display",
        "estimated_retail_price_display",
        "is_public",
        "is_featured",
        "is_reserved",
        "is_sold",
        "sale_channel_col",
        "is_deleted_col",
        "views_count",
        "whatsapp_clicks",
        "images_count",
        "created_by",
        "created_at",
    )
    list_filter = (
        "organization",
        "status",
        "compliance_status",
        "category",
        "provider",
        "pallet",
        "condition",
        "needs_platform_sync",
        "is_deleted",
        "is_public",
        "is_featured",
        "is_reserved",
        "is_sold",
        "sold_channel_type",
        "sold_marketplace",
        "created_at",
    )
    search_fields = ("ai_title", "raw_note", "ai_description", "provider__name", "organization__name")
    inlines = [ProductImageInline, ProductListingLinkInline, ProductClarificationInline, ProductStatusLogInline]
    readonly_fields = (
        "created_at",
        "updated_at",
        "sold_at",
        "last_platform_synced_at",
        "platform_sync_reasons",
        "compliance_checked_at",
        "ai_research_data",
        "ai_policy_keywords",
        "batch_session",
        "deleted_at",
        "deleted_by",
        "views_count",
        "whatsapp_clicks",
    )
    actions = ["soft_delete_selected", "restore_selected", "recheck_stage1_compliance"]
    list_select_related = ("organization", "category", "provider", "pallet", "created_by", "batch_session", "sold_marketplace")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def needs_platform_sync_col(self, obj):
        if obj.needs_platform_sync:
            badges = obj.platform_sync_reason_badges
            if badges:
                icons = " ".join(b["icon"] for b in badges)
                labels = ", ".join(str(b["label"]) for b in badges)
                return format_html(
                    '<span style="color:#d97706; font-weight:700;" title="{}">⚠️ {} <span style="font-size:0.85em;">[{}]</span></span>',
                    labels,
                    _("Out of Sync"),
                    icons,
                )
            return format_html('<span style="color:#d97706; font-weight:700;">⚠️ {}</span>', _("Out of Sync"))
        return format_html('<span style="color:#16a34a; font-weight:600;">✓ {}</span>', _("Synced"))

    needs_platform_sync_col.short_description = _("Sync")
    needs_platform_sync_col.admin_order_field = "needs_platform_sync"

    def acquisition_cost_display(self, obj):
        if obj.acquisition_cost is not None:
            return f"€{obj.acquisition_cost:.2f}"
        return "-"

    acquisition_cost_display.short_description = _("Acq. Cost (€)")

    def sale_price_display(self, obj):
        if obj.sale_price is not None:
            return f"€{obj.sale_price:.2f}"
        return "-"

    sale_price_display.short_description = _("Price (€)")

    def estimated_resale_price_display(self, obj):
        if obj.estimated_resale_price is not None:
            return f"€{obj.estimated_resale_price:.2f}"
        return "-"

    estimated_resale_price_display.short_description = _("Est. Resale (€)")

    def estimated_retail_price_display(self, obj):
        if obj.estimated_retail_price is not None:
            return f"€{obj.estimated_retail_price:.2f}"
        return "-"

    estimated_retail_price_display.short_description = _("Est. Retail (€)")

    def images_count(self, obj):
        return obj.images.count()

    images_count.short_description = _("Images")

    def sale_channel_col(self, obj):
        display = obj.sale_channel_display
        if not display or display == "-":
            return "-"
        if obj.sold_channel_type == SaleChannelType.IN_STORE:
            return format_html('<span style="color:#047857; font-weight:600;">🏪 {}</span>', display)
        if obj.sold_channel_type == SaleChannelType.MARKETPLACE:
            return format_html('<span style="color:#2563eb; font-weight:600;">🌐 {}</span>', display)
        return format_html('<span style="color:#475569; font-weight:600;">📦 {}</span>', display)

    sale_channel_col.short_description = _("Sale Channel")

    def is_deleted_col(self, obj):
        if obj.is_deleted:
            return format_html('<span style="color:#b91c1c; font-weight:700;">🗑️ {}</span>', _("Erased"))
        return format_html('<span style="color:#16a34a; font-weight:600;">✓ {}</span>', _("Active"))

    is_deleted_col.short_description = _("Catalog State")
    is_deleted_col.admin_order_field = "is_deleted"

    def compliance_badge_col(self, obj):
        if obj.compliance_status == ComplianceVerdict.REJECTED:
            return format_html(
                '<span style="background-color:#fee2e2; color:#991b1b; padding:2px 8px; border-radius:9999px; font-weight:700; font-size:11px;">🚫 {} ({})</span>',
                _("Violation"),
                obj.compliance_risk_score,
            )
        if obj.compliance_status == ComplianceVerdict.MANUAL_REVIEW:
            return format_html(
                '<span style="background-color:#fef3c7; color:#92400e; padding:2px 8px; border-radius:9999px; font-weight:700; font-size:11px;">⚠️ {} ({})</span>',
                _("Review"),
                obj.compliance_risk_score,
            )
        return format_html(
            '<span style="background-color:#dcfce7; color:#166534; padding:2px 8px; border-radius:9999px; font-weight:600; font-size:11px;">🛡️ {}</span>',
            _("Safe"),
        )

    compliance_badge_col.short_description = _("Compliance")
    compliance_badge_col.admin_order_field = "compliance_status"

    @admin.action(description=_("Move selected products to trash"))
    def soft_delete_selected(self, request, queryset):
        count = 0
        for p in queryset.filter(is_deleted=False):
            p.soft_delete(user=request.user)
            count += 1
        self.message_user(request, _("Moved %(count)d product(s) to trash.") % {"count": count})

    @admin.action(description=_("Restore selected products from trash"))
    def restore_selected(self, request, queryset):
        count = 0
        for p in queryset.filter(is_deleted=True):
            p.restore(user=request.user)
            count += 1
        self.message_user(request, _("Restored %(count)d product(s) from trash.") % {"count": count})

    @admin.action(description=_("Re-evaluate Stage 1 policy compliance (0 tokens)"))
    def recheck_stage1_compliance(self, request, queryset):
        from .services.compliance_service import evaluate_stage1_local_for_product

        count = 0
        for p in queryset:
            p.apply_compliance_result(evaluate_stage1_local_for_product(p), commit=True)
            count += 1
        self.message_user(request, _("Evaluated Stage 1 policy compliance for %(count)d product(s).") % {"count": count})


@admin.register(ProductImage, site=admin_site)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "order", "image", "created_at")
    list_filter = ("created_at",)
    search_fields = ("product__ai_title", "product__raw_note")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


class AIPromptConfigurationAdminForm(forms.ModelForm):
    class Meta:
        model = AIPromptConfiguration
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        available = fetch_available_gemini_models(force_refresh=False)
        known_ids = {m_id for m_id, _ in available}

        def _choices_with_current(field_name: str, include_inherit: bool = False) -> list[tuple[str, str]]:
            choices: list[tuple[str, str]] = []
            if include_inherit:
                choices.append(("", _("— Inherit Primary Model Name —")))
            choices.extend(available)
            current_vals = [
                getattr(self.instance, field_name, "") if self.instance else "",
                self.initial.get(field_name, "") if self.initial else "",
                self.data.get(self.add_prefix(field_name), "") if self.data else "",
            ]
            seen = set(known_ids) | {""}
            for val in current_vals:
                clean_val = str(val or "").strip()
                if clean_val and clean_val not in seen:
                    choices.append((clean_val, f"{clean_val} ({_('Custom')})"))
                    seen.add(clean_val)
            return choices

        if "model_name" in self.fields:
            self.fields["model_name"].widget = forms.Select(
                choices=_choices_with_current("model_name", include_inherit=False)
            )
        for override_field in ("intake_model_name", "compliance_model_name", "policy_sync_model_name"):
            if override_field in self.fields:
                self.fields[override_field].widget = forms.Select(
                    choices=_choices_with_current(override_field, include_inherit=True)
                )
        if "temperature" in self.fields:
            self.fields["temperature"].help_text = _(
                "Sampling temperature between 0.0 and 1.0 (use 0.0–0.1 for strict template consistency across runs)."
            )


@admin.register(AIPromptConfiguration, site=admin_site)
class AIPromptConfigurationAdmin(admin.ModelAdmin):
    form = AIPromptConfigurationAdminForm
    list_display = (
        "language",
        "model_name",
        "thinking_level",
        "task_overrides_summary",
        "temperature",
        "is_active_badge",
        "updated_at",
    )
    list_filter = ("is_active", "language", "thinking_level")
    search_fields = ("model_name", "intake_model_name", "compliance_model_name", "policy_sync_model_name", "system_instruction")
    readonly_fields = ("created_at", "updated_at")
    actions = ["refresh_gemini_models_action"]
    fieldsets = (
        (
            _("Model Parameters & Effort Control"),
            {
                "fields": ("language", "model_name", "thinking_level", "temperature"),
                "description": _(
                    "Select the primary Gemini model and thinking effort level. 'Low' effort is recommended "
                    "on Gemini 4 and 3.8 models to prevent overthinking and reduce output token spend by >60%."
                ),
            },
        ),
        (
            _("Task-Specific Model Overrides (Optional)"),
            {
                "fields": ("intake_model_name", "compliance_model_name", "policy_sync_model_name"),
                "description": _(
                    "Leave blank to inherit the primary Model Name across all workflows, or assign a lighter "
                    "model (e.g. gemini-3.5-flash-lite) to specific tasks. All tasks automatically self-heal "
                    "via fallback (gemini-4-hydrogen -> gemini-3.8-flash -> gemini-flash-latest) on 404/400 errors."
                ),
            },
        ),
        (
            _("Copywriting & Prompt Instructions"),
            {
                "fields": ("system_instruction",),
                "description": _(
                    "Define marketplace instructions, selling tone, and format guidelines. "
                    "Note: The system automatically appends assistant field notes and enforces "
                    "the structured title/description output schema."
                ),
            },
        ),
        (
            _("Status & Timestamps"),
            {
                "fields": ("is_active", "created_at", "updated_at"),
            },
        ),
    )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "refresh-models/",
                self.admin_site.admin_view(self.refresh_models_view),
                name="inventory_aipromptconfiguration_refresh_models",
            ),
        ]
        return custom_urls + urls

    def refresh_models_view(self, request):
        if not self.has_module_permission(request):
            raise PermissionDenied(_("Manager privileges required to refresh Gemini models."))
        if request.method == "POST":
            models = fetch_available_gemini_models(force_refresh=True)
            self.message_user(
                request,
                _("Refreshed Gemini model catalog from API (%(count)d compatible models available).")
                % {"count": len(models)},
                level=messages.SUCCESS,
            )
        return redirect("admin:inventory_aipromptconfiguration_changelist")

    @admin.action(description=_("Refresh available Gemini models from Google AI API"))
    def refresh_gemini_models_action(self, request, queryset):
        models = fetch_available_gemini_models(force_refresh=True)
        self.message_user(
            request,
            _("Refreshed Gemini model catalog from API (%(count)d compatible models available).")
            % {"count": len(models)},
            level=messages.SUCCESS,
        )

    def task_overrides_summary(self, obj):
        parts = []
        if obj.intake_model_name:
            parts.append(f"Intake: {obj.intake_model_name}")
        if obj.compliance_model_name:
            parts.append(f"Compliance: {obj.compliance_model_name}")
        if obj.policy_sync_model_name:
            parts.append(f"Sync: {obj.policy_sync_model_name}")
        return ", ".join(parts) if parts else _("All inherit primary")

    task_overrides_summary.short_description = _("Task Overrides")

    def is_active_badge(self, obj):
        if obj.is_active:
            return format_html(
                '<span style="background-color: #d1fae5; color: #065f46; font-weight: 600; padding: 2px 8px; border-radius: 9999px;">{}</span>',
                _("Active"),
            )
        return format_html(
            '<span style="background-color: #f3f4f6; color: #4b5563; padding: 2px 8px; border-radius: 9999px;">{}</span>',
            _("Inactive"),
        )

    is_active_badge.short_description = _("Status")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(MarketplaceSite, site=admin_site)
class MarketplaceSiteAdmin(admin.ModelAdmin):
    formfield_overrides = URLFIELD_HTTPS_OVERRIDES
    list_display = (
        "name",
        "slug",
        "base_url",
        "is_active",
        "order",
        "links_count",
        "clauses_count",
        "policy_last_synced_at",
        "updated_at",
    )
    list_editable = ("is_active", "order")
    list_filter = ("is_active",)
    search_fields = ("name", "slug", "base_url", "policy_url")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("policy_content_hash", "policy_last_synced_at", "created_at", "updated_at")
    actions = ["sync_policies_from_url_or_text"]
    fieldsets = (
        (
            _("Platform Identity"),
            {"fields": ("name", "slug", "base_url", "is_active", "order")},
        ),
        (
            _("ClauseGuard Policy Sync"),
            {
                "fields": ("policy_url", "policy_raw_text", "policy_content_hash", "policy_last_synced_at"),
                "description": _(
                    "Configure the platform's prohibited items URL (or paste raw policy text if blocked by anti-bot rules), "
                    "then use the admin action or `manage.py sync_marketplace_policies` to index clauses."
                ),
            },
        ),
        (
            _("Timestamps"),
            {"fields": ("created_at", "updated_at")},
        ),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                _links_count=Count("product_links", distinct=True),
                _clauses_count=Count("policy_clauses", distinct=True),
            )
        )

    def links_count(self, obj):
        return getattr(obj, "_links_count", None) if hasattr(obj, "_links_count") else obj.product_links.count()

    links_count.short_description = _("Linked Products")

    def clauses_count(self, obj):
        return getattr(obj, "_clauses_count", None) if hasattr(obj, "_clauses_count") else obj.policy_clauses.count()

    clauses_count.short_description = _("Policy Clauses")

    @admin.action(description=_("Sync & extract policy clauses from URL / raw text"))
    def sync_policies_from_url_or_text(self, request, queryset):
        from .services.policy_sync_service import sync_site_policy

        synced = 0
        unchanged = 0
        failed = 0
        skipped = 0
        for site in queryset:
            result = sync_site_policy(site, force=False)
            if result["status"] == "synced":
                synced += 1
            elif result["status"] == "unchanged":
                unchanged += 1
            elif result["status"] == "extraction_failed":
                failed += 1
            else:
                skipped += 1
        self.message_user(
            request,
            _(
                "Policy sync complete: %(synced)d synced, %(unchanged)d unchanged, "
                "%(failed)d extraction failed, %(skipped)d skipped."
            )
            % {"synced": synced, "unchanged": unchanged, "failed": failed, "skipped": skipped},
        )

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(PolicyClause, site=admin_site)
class PolicyClauseAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "site_scope_col",
        "category",
        "severity_badge",
        "title_es",
        "is_active",
        "updated_at",
    )
    list_filter = ("severity", "is_active", "site", "category")
    search_fields = ("code", "title_es", "title_en", "description_es", "description_en", "category")
    readonly_fields = ("created_at", "updated_at")
    fields = (
        "code",
        "site",
        "category",
        "severity",
        "is_active",
        "title_es",
        "title_en",
        "description_es",
        "description_en",
        "hard_block_keywords",
        "weak_keywords",
        "exception_phrases",
        "created_at",
        "updated_at",
    )

    def site_scope_col(self, obj):
        if obj.site_id and obj.site:
            return obj.site.name
        return format_html('<span style="color:#0f766e; font-weight:700;">🌐 {}</span>', _("Global / Storefront"))

    site_scope_col.short_description = _("Platform Scope")

    def severity_badge(self, obj):
        colors = {
            PolicySeverity.CRITICAL: ("#fee2e2", "#991b1b"),
            PolicySeverity.HIGH: ("#fef3c7", "#92400e"),
            PolicySeverity.MEDIUM: ("#e0f2fe", "#075985"),
        }
        bg, fg = colors.get(obj.severity, ("#f1f5f9", "#334155"))
        return format_html(
            '<span style="background-color:{}; color:{}; padding:2px 8px; border-radius:9999px; font-weight:700; font-size:11px;">{}</span>',
            bg,
            fg,
            obj.get_severity_display(),
        )

    severity_badge.short_description = _("Severity")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(ProductListingLink, site=admin_site)
class ProductListingLinkAdmin(admin.ModelAdmin):
    formfield_overrides = URLFIELD_HTTPS_OVERRIDES
    list_display = ("id", "product", "site", "url", "is_active", "clicks_count", "created_at")
    list_filter = ("site", "is_active", "created_at")
    search_fields = ("product__ai_title", "product__raw_note", "url")
    readonly_fields = ("clicks_count", "created_at", "updated_at")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(Category, site=admin_site)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "slug", "icon", "order", "is_active", "products_count")
    list_editable = ("order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "name_en", "slug")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")

    def products_count(self, obj):
        return obj.products.count()

    products_count.short_description = _("Products")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(Provider, site=admin_site)
class ProviderAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "organization",
        "provider_type",
        "pallets_count",
        "products_count",
        "is_active",
        "created_by",
        "created_at",
    )
    list_filter = ("organization", "provider_type", "is_active", "created_at")
    search_fields = ("name", "slug", "contact_info", "notes", "organization__name")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    ordering = ["name"]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                _pallets_count=Count("pallets", distinct=True),
                _products_count=Count("products", filter=Q(products__is_deleted=False), distinct=True),
            )
        )

    def pallets_count(self, obj):
        return getattr(obj, "_pallets_count", obj.pallets.count())

    pallets_count.short_description = _("Pallets")
    pallets_count.admin_order_field = "_pallets_count"

    def products_count(self, obj):
        return getattr(obj, "_products_count", obj.products.filter(is_deleted=False).count())

    products_count.short_description = _("Products")
    products_count.admin_order_field = "_products_count"

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(Pallet, site=admin_site)
class PalletAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "organization",
        "provider",
        "received_date",
        "products_count",
        "purchase_price_display",
        "estimated_value_display",
        "created_by",
        "created_at",
    )
    list_filter = ("organization", "provider", "received_date", "created_at")
    search_fields = ("number", "notes", "provider__name", "created_by__username", "organization__name")
    list_select_related = ("organization", "provider", "created_by")
    readonly_fields = ("created_at", "updated_at")
    ordering = ["-number"]

    def products_count(self, obj):
        return obj.products.count()

    products_count.short_description = _("Products")

    def purchase_price_display(self, obj):
        if obj.purchase_price is not None:
            return f"€{obj.purchase_price}"
        return "-"

    purchase_price_display.short_description = _("Purchase Price")

    def estimated_value_display(self, obj):
        if obj.estimated_value is not None:
            return f"€{obj.estimated_value}"
        return "-"

    estimated_value_display.short_description = _("Estimated Value")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(StorefrontConfiguration, site=admin_site)
class StorefrontConfigurationAdmin(admin.ModelAdmin):
    formfield_overrides = URLFIELD_HTTPS_OVERRIDES
    list_display = (
        "store_name",
        "store_domain",
        "whatsapp_number",
        "store_address",
        "contact_email",
        "updated_at",
    )
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        if StorefrontConfiguration.objects.exists():
            return False
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return False

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(ProductClarification, site=admin_site)
class ProductClarificationAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "category", "is_direct_note", "status", "asked_by", "answered_by", "created_at")
    list_filter = ("category", "is_direct_note", "status", "created_at")
    search_fields = ("product__ai_title", "product__raw_note", "question", "answer")
    readonly_fields = ("created_at", "answered_at")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(DatabaseBackupLog, site=admin_site)
class DatabaseBackupLogAdmin(admin.ModelAdmin):
    list_display = (
        "filename",
        "status_badge",
        "file_size_display",
        "duration_seconds_display",
        "trigger_type_badge",
        "triggered_by",
        "created_at",
    )
    list_filter = ("status", "trigger_type", "created_at")
    search_fields = ("filename", "remote_path", "error_message", "triggered_by__username")
    readonly_fields = (
        "filename",
        "remote_path",
        "file_size",
        "duration_seconds",
        "status",
        "trigger_type",
        "triggered_by",
        "error_message",
        "created_at",
    )
    change_list_template = "admin/inventory/databasebackuplog/change_list.html"

    def status_badge(self, obj):
        if obj.status == BackupStatus.SUCCESS:
            return format_html(
                '<span style="background-color: #d1fae5; color: #065f46; font-weight: 600; padding: 2px 8px; border-radius: 9999px;">{}</span>',
                obj.get_status_display(),
            )
        return format_html(
            '<span style="background-color: #fee2e2; color: #991b1b; font-weight: 600; padding: 2px 8px; border-radius: 9999px;">{}</span>',
            obj.get_status_display(),
        )

    status_badge.short_description = _("Status")

    def trigger_type_badge(self, obj):
        bg = "#e0e7ff" if obj.trigger_type == BackupTriggerType.MANUAL else "#f3f4f6"
        color = "#3730a3" if obj.trigger_type == BackupTriggerType.MANUAL else "#4b5563"
        return format_html(
            '<span style="background-color: {}; color: {}; padding: 2px 8px; border-radius: 9999px; font-size: 12px;">{}</span>',
            bg,
            color,
            obj.get_trigger_type_display(),
        )

    trigger_type_badge.short_description = _("Trigger")

    def duration_seconds_display(self, obj):
        return f"{obj.duration_seconds:.2f}s"

    duration_seconds_display.short_description = _("Duration")

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "trigger-backup/",
                self.admin_site.admin_view(self.trigger_backup_view),
                name="inventory_databasebackuplog_trigger_backup",
            ),
        ]
        return custom_urls + urls

    def trigger_backup_view(self, request):
        if not self.has_module_permission(request):
            raise PermissionDenied(_("Manager privileges required to trigger backups."))

        if request.method == "POST":
            log = backup_database(
                trigger_type=BackupTriggerType.MANUAL,
                triggered_by=request.user,
            )
            if log.status == BackupStatus.SUCCESS:
                self.message_user(
                    request,
                    _("Database backup created successfully: %(filename)s (%(size)s)")
                    % {"filename": log.filename, "size": log.file_size_display},
                    level=messages.SUCCESS,
                )
            else:
                self.message_user(
                    request,
                    _("Database backup failed: %(error)s") % {"error": log.error_message},
                    level=messages.ERROR,
                )
            return redirect("admin:inventory_databasebackuplog_changelist")

        context = {
            **self.admin_site.each_context(request),
            "title": _("Confirm Database Backup"),
            "opts": self.model._meta,
        }
        return render(request, "admin/inventory/databasebackuplog/confirm_backup.html", context)

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(PushSubscription, site=admin_site)
class PushSubscriptionAdmin(admin.ModelAdmin):
    formfield_overrides = URLFIELD_HTTPS_OVERRIDES
    list_display = (
        "id",
        "user",
        "short_endpoint",
        "is_active",
        "user_agent_short",
        "updated_at",
    )
    list_filter = ("is_active", "created_at", "updated_at")
    search_fields = ("user__username", "endpoint", "user_agent")
    readonly_fields = ("created_at", "updated_at")
    actions = ["send_test_push_action"]

    def short_endpoint(self, obj):
        return f"{obj.endpoint[:60]}..." if len(obj.endpoint) > 60 else obj.endpoint

    short_endpoint.short_description = _("Push Endpoint")

    def user_agent_short(self, obj):
        if not obj.user_agent:
            return "-"
        return f"{obj.user_agent[:50]}..." if len(obj.user_agent) > 50 else obj.user_agent

    user_agent_short.short_description = _("User Agent")

    @admin.action(description=_("Send test push notification"))
    def send_test_push_action(self, request, queryset):
        from .services.push_service import is_push_configured, send_push_to_subscription

        if not is_push_configured():
            self.message_user(
                request,
                _("Web Push VAPID keys are not configured in settings/.env."),
                level=messages.WARNING,
            )
            return

        sent_count = 0
        for sub in queryset:
            if send_push_to_subscription(
                subscription=sub,
                title=str(_("🔔 Rápido Pack Test Alert")),
                body=str(_("Push notifications are working on this device!")),
                url=reverse("inventory:dashboard"),
                tag="2ndhand-test-push",
            ):
                sent_count += 1

        self.message_user(
            request,
            _("Successfully sent %(count)d test push notification(s).") % {"count": sent_count},
            level=messages.SUCCESS if sent_count > 0 else messages.WARNING,
        )

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(ProductStatusLog, site=admin_site)
class ProductStatusLogAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "product_link",
        "from_status_badge",
        "to_status_badge",
        "changed_by_display",
        "trigger",
        "notes_short",
        "created_at",
    )
    list_filter = ("to_status", "from_status", "trigger", "created_at")
    search_fields = (
        "product__id",
        "product__ai_title",
        "product__raw_note",
        "product_id_snapshot",
        "product_title_snapshot",
        "changed_by__username",
        "notes",
    )
    date_hierarchy = "created_at"
    readonly_fields = (
        "product",
        "product_id_snapshot",
        "product_title_snapshot",
        "from_status_badge",
        "to_status_badge",
        "changed_by",
        "trigger",
        "notes",
        "created_at",
    )
    ordering = ["-created_at"]

    def product_link(self, obj):
        if obj.product_id and obj.product:
            url = reverse("admin:inventory_product_change", args=[obj.product_id])
            return format_html('<a href="{}">#{} - {}</a>', url, obj.product_id, obj.product.display_title)
        if obj.product_id_snapshot or obj.product_title_snapshot:
            pid = obj.product_id_snapshot or "?"
            title = obj.product_title_snapshot or _("Deleted Product")
            return format_html(
                '<span style="color: #94a3b8; font-style: italic;">#{} - {} ({})</span>',
                pid,
                title,
                _("Purged"),
            )
        return format_html('<span style="color: #94a3b8; font-style: italic;">{}</span>', _("Unknown / Purged"))

    product_link.short_description = _("Product")

    def from_status_badge(self, obj):
        if not obj.from_status:
            return format_html('<span style="color: #64748b; font-style: italic;">{}</span>', _("New"))
        return format_status_badge(obj.from_status)

    from_status_badge.short_description = _("From Status")

    def to_status_badge(self, obj):
        if not obj.to_status:
            return format_html(
                '<span style="background-color: #fee2e2; color: #991b1b; padding: 2px 8px; border-radius: 9999px; font-weight: 600; font-size: 11px; text-transform: uppercase;">{}</span>',
                _("Purged"),
            )
        return format_status_badge(obj.to_status)

    to_status_badge.short_description = _("To Status")

    def changed_by_display(self, obj):
        if obj.changed_by:
            return obj.changed_by.username
        return format_html('<span style="color: #64748b; font-style: italic;">{}</span>', _("System / Automatic"))

    changed_by_display.short_description = _("Changed By")

    def notes_short(self, obj):
        if not obj.notes:
            return "-"
        return f"{obj.notes[:60]}..." if len(obj.notes) > 60 else obj.notes

    notes_short.short_description = _("Notes")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class BatchProductInline(admin.TabularInline):
    model = Product
    fk_name = "batch_session"
    fields = ("id", "display_title", "status", "sale_price", "created_at")
    readonly_fields = ("id", "display_title", "status", "sale_price", "created_at")
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))


@admin.register(IntakeBatchSession, site=admin_site)
class IntakeBatchSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "assistant_display",
        "product_count",
        "is_notified_badge",
        "started_at",
        "last_activity_at",
        "closed_at",
    )
    list_filter = ("is_notified", "started_at")
    search_fields = ("assistant__username", "assistant__first_name", "assistant__last_name", "assistant__email")
    date_hierarchy = "last_activity_at"
    readonly_fields = (
        "assistant",
        "started_at",
        "last_activity_at",
        "product_count",
        "is_notified",
        "closed_at",
        "created_at",
        "updated_at",
    )
    inlines = [BatchProductInline]
    ordering = ["-last_activity_at"]

    def assistant_display(self, obj):
        name = obj.assistant.get_full_name() or obj.assistant.username
        return f"{name} (@{obj.assistant.username})"

    assistant_display.short_description = _("Assistant")

    def is_notified_badge(self, obj):
        if obj.is_notified:
            return format_html(
                '<span style="background-color: #d1fae5; color: #065f46; padding: 2px 8px; border-radius: 9999px; font-size: 11px; font-weight: 600;">{}</span>',
                _("Notified"),
            )
        return format_html(
            '<span style="background-color: #fef3c7; color: #92400e; padding: 2px 8px; border-radius: 9999px; font-size: 11px; font-weight: 600;">{}</span>',
            _("Pending"),
        )

    is_notified_badge.short_description = _("Push Status")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))







@admin.register(PromptAbuseLog, site=admin_site)
class PromptAbuseLogAdmin(admin.ModelAdmin):
    list_display = ("id", "organization", "endpoint", "user", "matched_rules_display", "was_blocked", "created_at")
    list_filter = ("organization", "endpoint", "was_blocked", "created_at")
    search_fields = ("endpoint", "excerpt", "user__username", "user__email", "organization__name")
    readonly_fields = ("organization", "user", "endpoint", "matched_rules", "excerpt", "was_blocked", "created_at")
    ordering = ("-created_at",)

    def matched_rules_display(self, obj):
        return ", ".join(obj.matched_rules or []) or "-"

    matched_rules_display.short_description = _("Matched Rules")

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and is_manager(request.user))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_superuser)


class SuperuserOnlyAdminMixin:
    """Restricts Django Admin access strictly to active superusers."""

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_active and request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and request.user.is_superuser)

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and request.user.is_superuser)

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_active and request.user.is_superuser)

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_active and request.user.is_superuser)


class ReadOnlySuperuserAdminMixin(SuperuserOnlyAdminMixin):
    """Superuser-only read-only audit ledger mixin."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class OrganizationMembershipInline(admin.TabularInline):
    model = OrganizationMembership
    extra = 0
    autocomplete_fields = ("user",)


@admin.register(Organization, site=admin_site)
class OrganizationAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "slug",
        "owner",
        "monthly_volume_tier",
        "approval_status",
        "is_active",
        "is_internal_store",
        "created_at",
    )
    list_filter = ("approval_status", "monthly_volume_tier", "is_active", "is_internal_store", "created_at")
    search_fields = ("name", "slug", "owner__username", "owner__email")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    inlines = [OrganizationMembershipInline]
    ordering = ("id",)


@admin.register(OrganizationMembership, site=admin_site)
class OrganizationMembershipAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "organization", "user", "role", "is_active", "created_at")
    list_filter = ("role", "is_active", "organization")
    search_fields = ("organization__name", "user__username", "user__email")
    readonly_fields = ("created_at",)
    ordering = ("organization_id", "id")


@admin.register(Plan, site=admin_site)
class PlanAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "name_es",
        "monthly_price_eur",
        "trial_period_days",
        "trial_ai_credits",
        "stripe_coupon_id",
        "max_active_products",
        "monthly_ai_credits",
        "max_photos_per_product",
        "max_ai_photos_per_product",
        "max_seats",
        "display_order",
        "is_default",
        "is_unlimited",
        "is_active",
        "is_public",
    )
    list_filter = ("is_default", "is_unlimited", "is_active", "is_public")
    search_fields = ("code", "name", "name_es", "stripe_price_id", "stripe_coupon_id")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("display_order", "monthly_price_eur", "id")


@admin.register(Subscription, site=admin_site)
class SubscriptionAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "organization",
        "plan",
        "status",
        "billing_provider",
        "ai_credits_balance",
        "ai_credits_used_period",
        "trial_end",
        "cancel_at_period_end",
        "has_used_trial",
        "current_period_end",
    )
    list_filter = ("status", "billing_provider", "plan")
    search_fields = ("organization__name", "stripe_customer_id", "stripe_subscription_id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(OrganizationFeatureOverride, site=admin_site)
class OrganizationFeatureOverrideAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "organization",
        "max_active_products_override",
        "monthly_ai_credits_override",
        "max_photos_per_product_override",
        "max_ai_photos_per_product_override",
        "max_seats_override",
        "updated_by",
        "updated_at",
    )
    search_fields = ("organization__name", "notes")
    readonly_fields = ("updated_at",)


@admin.register(AICreditLedger, site=admin_site)
class AICreditLedgerAdmin(ReadOnlySuperuserAdminMixin, admin.ModelAdmin):
    list_display = ("id", "organization", "action_key", "delta", "balance_after", "user", "product", "created_at")
    list_filter = ("action_key", "organization", "created_at")
    search_fields = ("organization__name", "user__username", "action_key")
    readonly_fields = ("organization", "user", "product", "action_key", "delta", "balance_after", "metadata", "created_at")
    ordering = ("-created_at", "-id")


@admin.register(FeatureDemandEvent, site=admin_site)
class FeatureDemandEventAdmin(ReadOnlySuperuserAdminMixin, admin.ModelAdmin):
    list_display = ("id", "organization", "feature_key", "source_view", "user", "created_at")
    list_filter = ("feature_key", "source_view", "organization", "created_at")
    search_fields = ("organization__name", "feature_key", "user__username")
    readonly_fields = ("organization", "user", "feature_key", "source_view", "created_at")
    ordering = ("-created_at", "-id")


@admin.register(PlatformAnalyticsSettings, site=admin_site)
class PlatformAnalyticsSettingsAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "singleton_key",
        "meta_pixel_enabled_override",
        "meta_pixel_id",
        "gtm_enabled_override",
        "gtm_container_id",
        "updated_by",
        "updated_at",
    )
    readonly_fields = ("singleton_key", "updated_by", "updated_at")

    def has_add_permission(self, request):
        if not super().has_add_permission(request):
            return False
        return not PlatformAnalyticsSettings.objects.exists()

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(SubscriberFeedback, site=admin_site)
class SubscriberFeedbackAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "category",
        "status",
        "organization",
        "user",
        "submitter_email",
        "email_sent",
        "created_at",
    )
    list_filter = ("status", "category", "email_sent", "created_at")
    search_fields = (
        "message",
        "admin_notes",
        "submitter_email",
        "submitter_phone",
        "organization__name",
        "user__username",
        "page_url",
    )
    readonly_fields = (
        "organization",
        "user",
        "category",
        "message",
        "page_url",
        "plan_code",
        "user_role",
        "viewport",
        "user_agent",
        "build_commit",
        "submitter_email",
        "submitter_phone",
        "email_sent",
        "resolved_at",
        "resolved_by",
        "created_at",
        "updated_at",
    )
    list_select_related = ("organization", "user", "resolved_by")
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        if obj.status == FeedbackStatus.RESOLVED and obj.resolved_at is None:
            obj.resolved_at = timezone.now()
            obj.resolved_by = request.user
        elif obj.status == FeedbackStatus.OPEN:
            obj.resolved_at = None
            obj.resolved_by = None
        super().save_model(request, obj, form, change)


@admin.register(TrialRedemption, site=admin_site)
class TrialRedemptionAdmin(ReadOnlySuperuserAdminMixin, admin.ModelAdmin):
    list_display = ("id", "plan_code", "email_hash", "organization", "stripe_customer_id", "redeemed_at")
    list_filter = ("plan_code", "redeemed_at")
    search_fields = ("email_hash", "organization__name", "stripe_customer_id", "stripe_subscription_id")
    readonly_fields = (
        "email_hash",
        "organization",
        "plan_code",
        "stripe_customer_id",
        "stripe_subscription_id",
        "redeemed_at",
    )
    ordering = ("-redeemed_at",)


@admin.register(StripeWebhookEvent, site=admin_site)
class StripeWebhookEventAdmin(ReadOnlySuperuserAdminMixin, admin.ModelAdmin):
    list_display = ("event_id", "event_type", "status", "livemode", "organization", "received_at", "processed_at")
    list_filter = ("status", "livemode", "event_type", "received_at")
    search_fields = ("event_id", "event_type", "organization__name", "error_message")
    readonly_fields = (
        "event_id",
        "event_type",
        "livemode",
        "status",
        "organization",
        "payload_summary",
        "error_message",
        "received_at",
        "processed_at",
    )
    ordering = ("-received_at",)

