import ipaddress
from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from .models import (
    Category,
    ClarificationCategory,
    ClarificationStatus,
    MarketplaceSite,
    MonthlyVolumeTier,
    Pallet,
    Product,
    ProductClarification,
    ProductCondition,
    ProductStatus,
    Provider,
    ProviderType,
    SaleChannelType,
    get_default_organization,
    normalize_optional_phone,
    validate_optional_phone,
)
from .services.compliance_service import sanitize_policy_keywords
from .services.origin_service import build_intake_origin_choices, parse_origin_token
from .services.turnstile_service import verify_turnstile_token


class PalletChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        base = f"{_('Pallet #')}{obj.number} ({obj.received_date.strftime('%Y-%m-%d')})"
        if obj.provider_id and obj.provider:
            return f"{base} · {obj.provider.name}"
        return base


def extract_validated_client_ip(request) -> str | None:
    """
    Extract and validate the client IP from proxy headers without trusting
    spoofable leftmost X-Forwarded-For entries.
    """
    if not request:
        return None

    candidates: list[str] = []
    cf_ip = (request.META.get("HTTP_CF_CONNECTING_IP") or "").strip()
    if cf_ip:
        candidates.append(cf_ip)

    x_forwarded = (request.META.get("HTTP_X_FORWARDED_FOR") or "").strip()
    if x_forwarded:
        hops = [part.strip() for part in x_forwarded.split(",") if part.strip()]
        if hops:
            candidates.append(hops[-1])

    remote_addr = (request.META.get("REMOTE_ADDR") or "").strip()
    if remote_addr:
        candidates.append(remote_addr)

    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
    return None


def _increment_rate_limit(rate_key: str, rate_window: int) -> None:
    """Atomically records an attempt against a per-IP cache throttle."""
    cache.add(rate_key, 0, timeout=rate_window)
    try:
        cache.incr(rate_key)
    except ValueError:
        cache.set(rate_key, 1, timeout=rate_window)


def validate_form_turnstile(
    data,
    *,
    remote_ip: str | None = None,
    expected_action: str | None = None,
) -> None:
    """Validate a Cloudflare Turnstile token from POST data when TURNSTILE_ENABLED is active."""
    if not getattr(settings, "TURNSTILE_ENABLED", False):
        return
    turnstile_token = (data.get("cf-turnstile-response") or "").strip()
    if not turnstile_token:
        raise forms.ValidationError(
            _("Please complete the security challenge."),
            code="turnstile_missing",
        )
    if not verify_turnstile_token(
        turnstile_token,
        remote_ip=remote_ip,
        expected_action=expected_action,
    ):
        raise forms.ValidationError(
            _("Security verification failed. Please try again."),
            code="turnstile_failed",
        )


class TurnstileValidationMixin:
    """
    Mixin for Django authentication forms that enforces login rate limiting and
    validates Cloudflare Turnstile tokens prior to evaluating password credentials.
    """

    turnstile_action: str | None = None

    def clean(self):
        remote_ip = extract_validated_client_ip(getattr(self, "request", None))
        username = "".join((self.cleaned_data.get("username") or self.data.get("username") or "").split()).lower()
        rate_limit = getattr(settings, "LOGIN_RATE_LIMIT_ATTEMPTS", 10)
        rate_window = getattr(settings, "LOGIN_RATE_LIMIT_WINDOW_SECONDS", 300)
        rate_key = f"login_fail:{remote_ip or 'local'}:{username}"

        attempts = cache.get(rate_key, 0)
        if attempts >= rate_limit:
            raise forms.ValidationError(
                _("Too many failed login attempts. Please wait a few minutes and try again."),
                code="rate_limited",
            )

        validate_form_turnstile(
            self.data,
            remote_ip=remote_ip,
            expected_action=self.turnstile_action,
        )

        try:
            cleaned_data = super().clean()
        except forms.ValidationError:
            cache.set(rate_key, attempts + 1, timeout=rate_window)
            raise

        cache.delete(rate_key)
        return cleaned_data


class TurnstileAuthenticationForm(TurnstileValidationMixin, AuthenticationForm):
    """
    Public login authentication form requiring Cloudflare Turnstile verification.
    """

    turnstile_action = "login"


class TurnstileAdminAuthenticationForm(TurnstileValidationMixin, AdminAuthenticationForm):
    """
    Django Admin authentication form requiring Cloudflare Turnstile verification.
    """

    turnstile_action = "admin_login"


class TurnstilePasswordResetForm(PasswordResetForm):
    """Password reset request form protected by per-IP throttling and Cloudflare Turnstile."""

    turnstile_action = "password_reset"

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)

    def clean(self):
        remote_ip = extract_validated_client_ip(self.request)
        rate_limit = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_ATTEMPTS", 5)
        rate_window = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS", 300)
        rate_key = f"pw_reset:{remote_ip or 'local'}"
        attempts = cache.get(rate_key, 0)
        if attempts >= rate_limit:
            raise forms.ValidationError(
                _("Too many password reset requests. Please wait a few minutes and try again."),
                code="rate_limited",
            )

        try:
            validate_form_turnstile(
                self.data,
                remote_ip=remote_ip,
                expected_action=self.turnstile_action,
            )
            return super().clean()
        finally:
            _increment_rate_limit(rate_key, rate_window)


class TurnstileSetPasswordForm(SetPasswordForm):
    """Password reset confirmation form protected by Cloudflare Turnstile and per-IP throttling."""

    turnstile_action = "password_reset_confirm"

    def __init__(self, user, *args, request=None, **kwargs):
        self.request = request
        super().__init__(user, *args, **kwargs)

    def clean(self):
        remote_ip = extract_validated_client_ip(self.request)
        rate_limit = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_ATTEMPTS", 5)
        rate_window = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS", 300)
        rate_key = f"pw_reset_confirm:{remote_ip or 'local'}"
        attempts = cache.get(rate_key, 0)
        if attempts >= rate_limit:
            raise forms.ValidationError(
                _("Too many password reset attempts. Please wait a few minutes and try again."),
                code="rate_limited",
            )

        try:
            validate_form_turnstile(
                self.data,
                remote_ip=remote_ip,
                expected_action=self.turnstile_action,
            )
            return super().clean()
        finally:
            _increment_rate_limit(rate_key, rate_window)




class ProductIntakeForm(forms.ModelForm):
    raw_note = forms.CharField(
        max_length=5000,
        widget=forms.Textarea(attrs={
            "rows": 3,
            "maxlength": "5000",
            "aria-describedby": "rawNoteHelp",
            "placeholder": _("Brief description / field notes (e.g., 'Vintage 90s Nike windbreaker, blue/white, small tear on left sleeve')"),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent transition-[border-color,background-color,box-shadow] duration-150 ease-out motion-reduce:transition-none bg-[#F7FAFC] focus:bg-white resize-y"
        }),
        required=False,
        label=_("Raw Field Notes")
    )
    sale_price = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_value=Decimal("9999999.99"),
        decimal_places=2,
        required=False,
        label=_("Sale Price (€)"),
        widget=forms.NumberInput(attrs={
            "step": "0.01",
            "min": "0",
            "max": "9999999.99",
            "placeholder": "0.00",
            "inputmode": "decimal",
            "class": "w-full pl-8 pr-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent transition bg-[#F7FAFC] focus:bg-white font-semibold"
        }),
    )
    ai_title = forms.CharField(
        max_length=255,
        required=False,
        label=_("Identified Title"),
        widget=forms.HiddenInput(attrs={"id": "id_ai_title"}),
    )
    estimated_retail_price = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_value=Decimal("9999999.99"),
        decimal_places=2,
        required=False,
        label=_("Estimated Retail Price (€)"),
        widget=forms.HiddenInput(attrs={"id": "id_estimated_retail_price"}),
    )
    estimated_resale_price = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_value=Decimal("9999999.99"),
        decimal_places=2,
        required=False,
        label=_("Estimated Resale Price (€)"),
        widget=forms.HiddenInput(attrs={"id": "id_estimated_resale_price"}),
    )
    ai_policy_keywords = forms.CharField(
        required=False,
        label=_("AI Policy Keywords"),
        widget=forms.HiddenInput(attrs={"id": "id_ai_policy_keywords"}),
    )

    origin = forms.ChoiceField(
        choices=(),
        required=False,
        label=_("Product Origin"),
        widget=forms.Select(attrs={
            "id": "id_origin",
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )

    pallet = PalletChoiceField(
        queryset=Pallet.objects.select_related("provider").order_by("-number"),
        required=False,
        empty_label=_("— No Pallet (Individual Item) —"),
        label=_("Pallet Attribution"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )

    class Meta:
        model = Product
        fields = [
            "pallet",
            "raw_note",
            "sale_price",
            "ai_title",
            "estimated_retail_price",
            "estimated_resale_price",
            "ai_policy_keywords",
        ]

    def clean_ai_policy_keywords(self):
        return sanitize_policy_keywords(self.cleaned_data.get("ai_policy_keywords"))

    def __init__(self, *args, organization=None, can_use_pallets=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization or get_default_organization()
        if can_use_pallets is None:
            from .services.entitlements_service import has_feature

            can_use_pallets = has_feature(self.organization, "inventory_pallets")
        self.can_use_pallets = bool(can_use_pallets)
        if self.can_use_pallets:
            self.fields["origin"].choices = build_intake_origin_choices(organization=self.organization)
            self.fields["pallet"].queryset = (
                Pallet.objects.filter(organization=self.organization)
                .select_related("provider")
                .order_by("-number")
            )
        else:
            self.fields.pop("origin", None)
            self.fields.pop("pallet", None)

    def clean(self):
        cleaned_data = super().clean()
        if not self.can_use_pallets:
            cleaned_data["pallet"] = None
            cleaned_data["_resolved_provider"] = None
            return cleaned_data
        if "origin" in self.data:
            raw_origin = cleaned_data.get("origin", "")
            try:
                pallet, provider = parse_origin_token(raw_origin, organization=self.organization)
            except ValidationError as exc:
                self.add_error("origin", exc)
                return cleaned_data
            cleaned_data["pallet"] = pallet
            cleaned_data["_resolved_provider"] = provider
        else:
            pallet = cleaned_data.get("pallet")
            cleaned_data["_resolved_provider"] = pallet.provider if pallet else None
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.organization = self.organization
        if not instance.pallet_id:
            instance.provider = self.cleaned_data.get("_resolved_provider")
        if commit:
            instance.save()
        return instance


class ProductUpdateForm(forms.ModelForm):
    ai_title = forms.CharField(
        max_length=255,
        required=False,
        label=_("Listing Title"),
        widget=forms.TextInput(attrs={
            "maxlength": "255",
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] font-medium"
        }),
    )
    ai_description = forms.CharField(
        max_length=10000,
        required=False,
        label=_("Listing Description / Copy"),
        widget=forms.Textarea(attrs={
            "rows": 6,
            "maxlength": "10000",
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] font-mono leading-relaxed resize-y"
        }),
    )
    sale_price = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_value=Decimal("9999999.99"),
        decimal_places=2,
        required=False,
        label=_("Sale Price (€)"),
        widget=forms.NumberInput(attrs={
            "step": "0.01",
            "min": "0",
            "max": "9999999.99",
            "placeholder": "0.00",
            "inputmode": "decimal",
            "class": "w-full pl-8 pr-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0]",
        }),
    )
    status = forms.ChoiceField(
        choices=ProductStatus.choices,
        required=False,
        label=_("Lifecycle Status"),
        widget=forms.Select(attrs={
            "class": "w-full sm:w-auto px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    category = forms.ModelChoiceField(
        queryset=Category.objects.filter(is_active=True),
        required=False,
        empty_label=_("— Select Category —"),
        label=_("Storefront Category"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    condition = forms.ChoiceField(
        choices=[("", _("— Select Condition —")), *ProductCondition.choices],
        required=False,
        label=_("Condition State"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    sold_channel_type = forms.ChoiceField(
        choices=[("", "---------")] + list(SaleChannelType.choices),
        required=False,
        label=_("Sale Channel"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    sold_marketplace = forms.ModelChoiceField(
        queryset=MarketplaceSite.objects.filter(is_active=True).order_by("order", "name"),
        required=False,
        label=_("Marketplace Platform"),
        empty_label=_("---------"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    pallet = PalletChoiceField(
        queryset=Pallet.objects.select_related("provider").order_by("-number"),
        required=False,
        empty_label=_("— No Pallet (Individual Item) —"),
        label=_("Origin Pallet"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    provider = forms.ModelChoiceField(
        queryset=Provider.objects.filter(is_active=True).order_by("name"),
        required=False,
        empty_label=_("— No Provider —"),
        label=_("Origin Provider"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    acquisition_cost = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_value=Decimal("9999999.99"),
        decimal_places=2,
        required=False,
        label=_("Acquisition Cost (€)"),
        widget=forms.NumberInput(attrs={
            "step": "0.01",
            "min": "0",
            "max": "9999999.99",
            "placeholder": "0.00",
            "inputmode": "decimal",
            "class": "w-full pl-8 pr-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-mono tabular-nums font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white",
        }),
    )
    sold_channel_notes = forms.CharField(
        max_length=255,
        required=False,
        label=_("Sale Reference / Notes"),
        widget=forms.TextInput(attrs={
            "maxlength": "255",
            "placeholder": _("Ticket #, order ID, buyer username (optional)"),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] font-medium"
        }),
    )

    class Meta:
        model = Product
        fields = [
            "pallet",
            "provider",
            "acquisition_cost",
            "ai_title",
            "ai_description",
            "sale_price",
            "status",
            "is_sold",
            "sold_channel_type",
            "sold_marketplace",
            "sold_channel_notes",
            "category",
            "condition",
            "is_public",
            "is_featured",
            "is_reserved",
        ]
        labels = {
            "is_sold": _("Mark Product as Sold"),
            "is_public": _("Visible in Public Storefront"),
            "is_featured": _("Featured (⭐)"),
            "is_reserved": _("Reserved (⏳)"),
        }
        widgets = {
            "is_sold": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 text-[#0D1B3E] rounded border-slate-300 focus:ring-[#12B3B0] transition cursor-pointer"
            }),
            "is_public": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 text-teal-600 rounded border-slate-300 focus:ring-teal-500 transition cursor-pointer"
            }),
            "is_featured": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 text-amber-500 rounded border-slate-300 focus:ring-amber-500 transition cursor-pointer"
            }),
            "is_reserved": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 text-amber-600 rounded border-slate-300 focus:ring-amber-600 transition cursor-pointer"
            }),
        }

    def __init__(
        self,
        *args,
        organization=None,
        can_use_pallets=None,
        can_use_storefront=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.organization = (
            organization
            or (getattr(self.instance, "organization", None) if getattr(self.instance, "pk", None) else None)
            or get_default_organization()
        )
        if can_use_pallets is None or can_use_storefront is None:
            from .services.entitlements_service import has_feature

            if can_use_pallets is None:
                can_use_pallets = has_feature(self.organization, "inventory_pallets")
            if can_use_storefront is None:
                can_use_storefront = has_feature(self.organization, "public_storefront")
        self.can_use_pallets = bool(can_use_pallets)
        self.can_use_storefront = bool(can_use_storefront)
        self.fields["pallet"].queryset = (
            Pallet.objects.filter(organization=self.organization)
            .select_related("provider")
            .order_by("-number")
        )
        if self.instance and self.instance.sold_marketplace_id:
            self.fields["sold_marketplace"].queryset = MarketplaceSite.objects.filter(
                Q(is_active=True) | Q(id=self.instance.sold_marketplace_id)
            ).order_by("order", "name")
        provider_filter = Q(is_active=True, organization=self.organization)
        if self.instance and self.instance.provider_id:
            provider_filter = provider_filter | Q(id=self.instance.provider_id)
        self.fields["provider"].queryset = Provider.objects.filter(provider_filter).order_by("name")

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get("status")
        is_sold = cleaned_data.get("is_sold")
        sold_channel_type = cleaned_data.get("sold_channel_type")
        sold_marketplace = cleaned_data.get("sold_marketplace")
        pallet = cleaned_data.get("pallet")
        if pallet is not None:
            cleaned_data["provider"] = pallet.provider

        if self.instance and self.instance.pk:
            if not self.can_use_pallets:
                for field_name in ("pallet", "provider", "acquisition_cost"):
                    cleaned_data[field_name] = getattr(self.instance, field_name)

            has_storefront_flag = "storefront_controls_present" in self.data
            has_reserved_flag = has_storefront_flag or ("reserved_condition_controls_present" in self.data)
            if not (has_storefront_flag and self.can_use_storefront):
                for field_name in ("is_public", "is_featured", "category"):
                    if not (self.can_use_storefront and field_name in self.data):
                        cleaned_data[field_name] = getattr(self.instance, field_name)
            if not has_reserved_flag:
                for field_name in ("is_reserved", "condition"):
                    if field_name not in self.data:
                        cleaned_data[field_name] = getattr(self.instance, field_name)
        if self.instance and self.instance.pk and not is_sold and status == ProductStatus.READY:
            if self.instance.clarifications.filter(status=ClarificationStatus.PENDING).exists():
                self.add_error(
                    "status",
                    _("Cannot mark product as Ready to Publish while pending clarifications remain unresolved.")
                )

        is_marking_sold = bool(is_sold or status == ProductStatus.SOLD)
        if is_marking_sold:
            if not sold_channel_type:
                self.add_error(
                    "sold_channel_type",
                    _("Please select where this product was sold (In-Store, Marketplace, or Other).")
                )
            elif sold_channel_type == SaleChannelType.MARKETPLACE and not sold_marketplace:
                self.add_error(
                    "sold_marketplace",
                    _("Please select the marketplace platform where the product was sold.")
                )
        else:
            cleaned_data["sold_channel_type"] = ""
            cleaned_data["sold_marketplace"] = None
            cleaned_data["sold_channel_notes"] = ""

        return cleaned_data



class ProductClarificationForm(forms.ModelForm):
    category = forms.ChoiceField(
        choices=ClarificationCategory.choices,
        label=_("Category"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-amber-500 bg-white"
        }),
    )
    question = forms.CharField(
        max_length=2000,
        label=_("Question for Assistant"),
        widget=forms.Textarea(attrs={
            "rows": 2,
            "maxlength": "2000",
            "placeholder": _("Ask the assistant for missing info (e.g., 'Confirm pit-to-pit measurement or verify fabric composition tag')"),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-amber-500 resize-y"
        }),
    )

    class Meta:
        model = ProductClarification
        fields = ["category", "question"]


class ProductClarificationAnswerForm(forms.Form):
    answer = forms.CharField(
        max_length=3000,
        label=_("Answer"),
        widget=forms.Textarea(attrs={
            "rows": 2,
            "maxlength": "3000",
            "placeholder": _("Provide measurements, material details, or condition observations..."),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-amber-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] resize-y"
        }),
    )


class ProductDirectClarificationForm(forms.Form):
    category = forms.ChoiceField(
        choices=ClarificationCategory.choices,
        label=_("Category"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    note = forms.CharField(
        max_length=3000,
        label=_("Clarification Note / Details"),
        widget=forms.Textarea(attrs={
            "rows": 2,
            "maxlength": "3000",
            "placeholder": _("Add measurements, composition details, flaws, or inspection notes discovered after intake..."),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] resize-y"
        }),
    )

    def clean_note(self):
        note = self.cleaned_data.get("note", "").strip()
        if not note:
            raise forms.ValidationError(_("Clarification note cannot be empty."))
        return note


class PalletForm(forms.ModelForm):
    number = forms.IntegerField(
        min_value=1,
        max_value=2147483647,
        label=_("Pallet Number"),
        widget=forms.NumberInput(attrs={
            "min": "1",
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    provider = forms.ModelChoiceField(
        queryset=Provider.objects.filter(is_active=True).order_by("name"),
        required=False,
        empty_label=_("— No Provider —"),
        label=_("Provider"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    received_date = forms.DateField(
        label=_("Received Date"),
        widget=forms.DateInput(attrs={
            "type": "date",
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-medium focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    purchase_price = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_value=Decimal("9999999.99"),
        decimal_places=2,
        required=False,
        label=_("Purchase Price (€)"),
        widget=forms.NumberInput(attrs={
            "step": "0.01",
            "min": "0",
            "max": "9999999.99",
            "placeholder": "0.00",
            "inputmode": "decimal",
            "class": "w-full pl-8 pr-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    estimated_value = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_value=Decimal("9999999.99"),
        decimal_places=2,
        required=False,
        label=_("Estimated Value (€)"),
        widget=forms.NumberInput(attrs={
            "step": "0.01",
            "min": "0",
            "max": "9999999.99",
            "placeholder": "0.00",
            "inputmode": "decimal",
            "class": "w-full pl-8 pr-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white"
        }),
    )
    notes = forms.CharField(
        max_length=2000,
        required=False,
        label=_("Notes"),
        widget=forms.Textarea(attrs={
            "rows": 2,
            "maxlength": "2000",
            "placeholder": _("Supplier, condition notes, manifest details (optional)"),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white resize-y"
        }),
    )

    class Meta:
        model = Pallet
        fields = [
            "number",
            "provider",
            "received_date",
            "purchase_price",
            "estimated_value",
            "notes",
        ]

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = (
            organization
            or (getattr(self.instance, "organization", None) if getattr(self.instance, "pk", None) else None)
            or get_default_organization()
        )
        provider_filter = Q(is_active=True, organization=self.organization)
        if self.instance and self.instance.provider_id:
            provider_filter = provider_filter | Q(id=self.instance.provider_id)
        self.fields["provider"].queryset = Provider.objects.filter(provider_filter).order_by("name")

    def clean_number(self):
        number = self.cleaned_data.get("number")
        if number is not None:
            qs = Pallet.objects.filter(organization=self.organization, number=number)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(_("A pallet with this number already exists in your workspace."))
        return number

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.organization = self.organization
        if commit:
            instance.save()
        return instance


class ProviderForm(forms.ModelForm):
    name = forms.CharField(
        max_length=120,
        label=_("Provider Name"),
        widget=forms.TextInput(attrs={
            "maxlength": "120",
            "placeholder": _("e.g. LiquiStock Valencia, Amazon Returns ES"),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white",
        }),
    )
    provider_type = forms.ChoiceField(
        choices=ProviderType.choices,
        label=_("Origin Type"),
        widget=forms.Select(attrs={
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white",
        }),
    )
    contact_info = forms.CharField(
        max_length=255,
        required=False,
        label=_("Contact Info"),
        widget=forms.TextInput(attrs={
            "maxlength": "255",
            "placeholder": _("Phone, email, or warehouse location (optional)"),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white",
        }),
    )
    notes = forms.CharField(
        max_length=2000,
        required=False,
        label=_("Notes"),
        widget=forms.Textarea(attrs={
            "rows": 2,
            "maxlength": "2000",
            "placeholder": _("Commercial terms, minimum order, or supplier notes (optional)"),
            "class": "w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] bg-white resize-y",
        }),
    )

    class Meta:
        model = Provider
        fields = [
            "name",
            "provider_type",
            "contact_info",
            "notes",
            "is_active",
        ]
        labels = {
            "is_active": _("Active in intake & staging selectors"),
        }
        widgets = {
            "is_active": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 text-[#0D1B3E] rounded border-slate-300 focus:ring-[#12B3B0] transition cursor-pointer",
            }),
        }

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = (
            organization
            or (getattr(self.instance, "organization", None) if getattr(self.instance, "pk", None) else None)
            or get_default_organization()
        )

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if name:
            qs = Provider.objects.filter(organization=self.organization, name=name)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(_("A provider with this name already exists in your workspace."))
        return name

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.organization = self.organization
        if commit:
            instance.save()
        return instance


class SaaSRegistrationForm(forms.Form):
    """
    Self-service SaaS workspace & owner sign-up form with Turnstile bot protection,
    IP throttling, password strength validation, and unique email enforcement.
    """

    full_name = forms.CharField(
        max_length=150,
        label=_("Full Name"),
        widget=forms.TextInput(attrs={
            "id": "id_full_name",
            "autocomplete": "name",
            "enterkeyhint": "next",
            "maxlength": "150",
            "placeholder": _("e.g. Laura Martínez"),
            "class": "w-full px-4 py-3 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent bg-[#F7FAFC] focus:bg-white",
        }),
    )
    phone = forms.CharField(
        max_length=32,
        required=False,
        validators=[validate_optional_phone],
        label=_("Phone Number"),
        widget=forms.TextInput(attrs={
            "id": "id_phone",
            "type": "tel",
            "autocomplete": "tel",
            "enterkeyhint": "next",
            "maxlength": "32",
            "placeholder": _("e.g. +34 612 345 678"),
            "class": "w-full px-4 py-3 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent bg-[#F7FAFC] focus:bg-white",
        }),
    )
    workspace_name = forms.CharField(
        max_length=150,
        required=False,
        label=_("Store or Workspace Name"),
        widget=forms.TextInput(attrs={
            "id": "id_workspace_name",
            "autocomplete": "organization",
            "enterkeyhint": "next",
            "maxlength": "150",
            "placeholder": _("e.g. Vintage Valencia (optional)"),
            "class": "w-full px-4 py-3 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent bg-[#F7FAFC] focus:bg-white",
        }),
    )
    monthly_volume_tier = forms.ChoiceField(
        required=False,
        choices=[
            ("", _("Select monthly volume (optional)")),
            *MonthlyVolumeTier.choices,
        ],
        label=_("How many products do you usually manage per month?"),
        widget=forms.Select(attrs={
            "id": "id_monthly_volume_tier",
            "class": "w-full px-4 py-3 min-h-[48px] rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent bg-[#F7FAFC] focus:bg-white",
        }),
    )
    email = forms.EmailField(
        max_length=150,
        label=_("Email address"),
        widget=forms.EmailInput(attrs={
            "id": "id_email",
            "autocomplete": "username",
            "spellcheck": "false",
            "autocorrect": "off",
            "autocapitalize": "none",
            "enterkeyhint": "next",
            "maxlength": "150",
            "placeholder": _("you@email.com"),
            "class": "w-full px-4 py-3 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent bg-[#F7FAFC] focus:bg-white",
        }),
    )
    password = forms.CharField(
        min_length=8,
        label=_("Password"),
        widget=forms.PasswordInput(attrs={
            "id": "id_password",
            "autocomplete": "new-password",
            "enterkeyhint": "done",
            "minlength": "8",
            "placeholder": "••••••••",
            "class": "w-full px-4 py-3 pr-12 rounded-xl border border-slate-300 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent bg-[#F7FAFC] focus:bg-white",
        }),
    )

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)

    def clean_full_name(self):
        return " ".join((self.cleaned_data.get("full_name") or "").split())

    def clean_phone(self):
        return normalize_optional_phone(self.cleaned_data.get("phone"))

    def clean_workspace_name(self):
        return " ".join((self.cleaned_data.get("workspace_name") or "").split())

    def clean_email(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if email and User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists():
            raise ValidationError(
                _("An account with this email already exists. Try signing in or resetting your password."),
                code="duplicate_email",
            )
        return email

    def clean_password(self):
        from django.contrib.auth.password_validation import validate_password

        password = self.cleaned_data.get("password") or ""
        validate_password(password)
        return password

    def clean(self):
        remote_ip = extract_validated_client_ip(self.request)
        rate_limit = getattr(settings, "LOGIN_RATE_LIMIT_ATTEMPTS", 10)
        rate_window = getattr(settings, "LOGIN_RATE_LIMIT_WINDOW_SECONDS", 300)
        rate_key = f"register_attempt:{remote_ip or 'local'}"
        attempts = cache.get(rate_key, 0)
        if attempts >= rate_limit:
            raise forms.ValidationError(
                _("Too many registration attempts. Please wait a few minutes and try again."),
                code="rate_limited",
            )

        cleaned_data = super().clean()
        try:
            validate_form_turnstile(
                self.data,
                remote_ip=remote_ip,
                expected_action="register",
            )
        finally:
            _increment_rate_limit(rate_key, rate_window)

        return cleaned_data


_ACCOUNT_INPUT_CLASS = (
    "w-full px-4 py-3 min-h-[48px] rounded-xl border border-slate-300 text-base sm:text-sm "
    "focus:outline-none focus:ring-2 focus:ring-[#12B3B0] focus:border-transparent bg-[#F7FAFC] focus:bg-white"
)


class AccountProfileForm(forms.Form):
    """Self-service subscriber profile form (full name, optional phone, and owner-only workspace name)."""

    full_name = forms.CharField(
        max_length=150,
        label=_("Full Name"),
        widget=forms.TextInput(attrs={
            "id": "id_account_full_name",
            "autocomplete": "name",
            "maxlength": "150",
            "placeholder": _("e.g. Laura Martínez"),
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )
    phone = forms.CharField(
        max_length=32,
        required=False,
        validators=[validate_optional_phone],
        label=_("Phone Number"),
        widget=forms.TextInput(attrs={
            "id": "id_account_phone",
            "type": "tel",
            "autocomplete": "tel",
            "maxlength": "32",
            "placeholder": _("e.g. +34 612 345 678"),
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )
    workspace_name = forms.CharField(
        max_length=150,
        required=False,
        label=_("Store or Workspace Name"),
        widget=forms.TextInput(attrs={
            "id": "id_account_workspace_name",
            "autocomplete": "organization",
            "maxlength": "150",
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )

    def __init__(self, *args, user=None, profile=None, organization=None, can_edit_workspace=False, **kwargs):
        self.user = user
        self.profile = profile
        self.organization = organization
        self.can_edit_workspace = bool(can_edit_workspace and organization is not None)
        initial = dict(kwargs.pop("initial", {}) or {})
        if user is not None:
            initial.setdefault("full_name", user.first_name or "")
        if profile is not None:
            initial.setdefault("phone", profile.phone or "")
        if self.can_edit_workspace:
            initial.setdefault("workspace_name", organization.name or "")
        super().__init__(*args, initial=initial, **kwargs)
        if not self.can_edit_workspace:
            self.fields.pop("workspace_name", None)
        else:
            self.fields["workspace_name"].required = True

    def clean_full_name(self):
        value = " ".join((self.cleaned_data.get("full_name") or "").split())
        if not value:
            raise forms.ValidationError(_("Please enter your full name."))
        return value[:150]

    def clean_phone(self):
        return normalize_optional_phone(self.cleaned_data.get("phone"))

    def clean_workspace_name(self):
        value = " ".join((self.cleaned_data.get("workspace_name") or "").split())
        if self.can_edit_workspace and not value:
            raise forms.ValidationError(_("Workspace name cannot be empty."))
        return value[:150]


class AccountPasswordForm(forms.Form):
    """Authenticated password update form requiring current password verification."""

    current_password = forms.CharField(
        label=_("Current Password"),
        widget=forms.PasswordInput(attrs={
            "id": "id_pw_current_password",
            "autocomplete": "current-password",
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )
    new_password1 = forms.CharField(
        min_length=8,
        label=_("New Password"),
        widget=forms.PasswordInput(attrs={
            "id": "id_pw_new_password1",
            "autocomplete": "new-password",
            "placeholder": _("At least 8 characters"),
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )
    new_password2 = forms.CharField(
        label=_("Confirm New Password"),
        widget=forms.PasswordInput(attrs={
            "id": "id_pw_new_password2",
            "autocomplete": "new-password",
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        pw = self.cleaned_data.get("current_password") or ""
        if self.user is None or not self.user.check_password(pw):
            raise forms.ValidationError(_("Your current password is incorrect."))
        return pw

    def clean_new_password1(self):
        pw = self.cleaned_data.get("new_password1") or ""
        validate_password(pw, user=self.user)
        return pw

    def clean(self):
        cleaned = super().clean()
        pw1 = cleaned.get("new_password1")
        pw2 = cleaned.get("new_password2")
        if pw1 and pw2 and pw1 != pw2:
            self.add_error("new_password2", _("The two new passwords do not match."))
        return cleaned


class AccountEmailChangeForm(forms.Form):
    """Initiates a Mailjet-verified email change after verifying current password & uniqueness."""

    new_email = forms.EmailField(
        max_length=150,
        label=_("New Email Address"),
        widget=forms.EmailInput(attrs={
            "id": "id_account_new_email",
            "autocomplete": "email",
            "spellcheck": "false",
            "autocorrect": "off",
            "autocapitalize": "none",
            "maxlength": "150",
            "placeholder": _("new-address@shop.es"),
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )
    current_password = forms.CharField(
        label=_("Current Password"),
        widget=forms.PasswordInput(attrs={
            "id": "id_email_current_password",
            "autocomplete": "current-password",
            "class": _ACCOUNT_INPUT_CLASS,
        }),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_new_email(self):
        new_email = (self.cleaned_data.get("new_email") or "").strip().lower()
        current_email = ((self.user.email if self.user else "") or "").strip().lower()
        if current_email and new_email == current_email:
            raise forms.ValidationError(_("Please enter a different email address from your current one."))
        UserModel = get_user_model()
        qs = UserModel.objects.filter(Q(email__iexact=new_email) | Q(username__iexact=new_email))
        if self.user is not None and self.user.pk:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError(_("An account with this email address already exists."))
        return new_email

    def clean_current_password(self):
        pw = self.cleaned_data.get("current_password") or ""
        if self.user is None or not self.user.check_password(pw):
            raise forms.ValidationError(_("Your current password is incorrect."))
        return pw

