import logging
import re
from contextvars import ContextVar
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator, URLValidator
from django.db import models, transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from .middleware import get_current_user

logger = logging.getLogger(__name__)

HTTP_URL_VALIDATOR = URLValidator(
    schemes=["http", "https"],
    message=_("Enter a valid URL starting with http:// or https://."),
)


class ProviderType(models.TextChoices):
    WHOLESALER = "wholesaler", _("Wholesale / Liquidation Supplier")
    WALK_IN = "walk_in", _("In-Store Walk-In / Individual")
    OTHER = "other", _("Other Origin")


class ProductStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PRICE_PENDING = "price_pending", _("Price Pending")
    READY = "ready", _("Ready to Publish")
    PUBLISHED = "published", _("Published")
    AWAITING_INFO = "awaiting_info", _("Awaiting Info")
    SOLD = "sold", _("Sold")
    BLOCKED = "blocked", _("Blocked")


class SaleChannelType(models.TextChoices):
    IN_STORE = "in_store", _("In-Store / Physical Store")
    MARKETPLACE = "marketplace", _("Online Marketplace")
    OTHER = "other", _("Other / Direct Sale")


class ClarificationCategory(models.TextChoices):
    MEASUREMENTS = "measurements", _("Measurements / Sizing")
    TAG_COMPOSITION = "tag_composition", _("Tag / Brand / Composition")
    FLAWS_CONDITION = "flaws_condition", _("Flaws / Condition / Stains")
    MATERIAL_AUTHENTICITY = "material_authenticity", _("Material / Authenticity")
    GENERAL = "general", _("General Question")


class ClarificationStatus(models.TextChoices):
    PENDING = "pending", _("Pending")
    RESOLVED = "resolved", _("Resolved")


class BackupStatus(models.TextChoices):
    SUCCESS = "success", _("Success")
    FAILED = "failed", _("Failed")


class BackupTriggerType(models.TextChoices):
    SCHEDULED = "scheduled", _("Scheduled / CLI")
    MANUAL = "manual", _("Manual / Admin")


class ProductCondition(models.TextChoices):
    NEW_WITH_TAGS = "new_with_tags", _("New with tags")
    VERY_GOOD = "very_good", _("Very good")
    GOOD = "good", _("Good condition")
    VINTAGE = "vintage", _("Vintage")


class PlatformSyncReason(models.TextChoices):
    PHOTOS = "photos", _("Photos")
    TITLE = "title", _("Title")
    DESCRIPTION = "description", _("Description")
    PRICE = "price", _("Price")
    OTHER = "other", _("Other")


class PolicySeverity(models.TextChoices):
    CRITICAL = "critical", _("Critical (Prohibited)")
    HIGH = "high", _("High Risk (Restricted)")
    MEDIUM = "medium", _("Medium Risk (Conditional / Copy Rule)")


class ComplianceVerdict(models.TextChoices):
    APPROVED = "approved", _("Approved (Safe)")
    MANUAL_REVIEW = "manual_review", _("Manual Review (Warning)")
    REJECTED = "rejected", _("Policy Violation (High Risk)")


class ComplianceStage(models.TextChoices):
    STAGE_1_LEXICAL = "stage_1_lexical", _("Stage 1: Lexical Rule Match (0 Tokens)")
    STAGE_1_SAFE = "stage_1_safe", _("Stage 1: Semantic Safe Short-Circuit (0 Tokens)")
    STAGE_2_PIGGYBACK = "stage_2_piggyback", _("Stage 2: Piggybacked AI Check")
    STAGE_2_TARGETED = "stage_2_targeted", _("Stage 2: Targeted Clause AI Check")


OFFICIAL_CATEGORIES = (
    ("motor-y-accesorios", "Motor y accesorios", "Motors & Accessories", "two_wheeler", 1),
    ("moda-y-accesorios", "Moda y accesorios", "Fashion & Accessories", "apparel", 2),
    ("tecnologia-y-electronica", "Tecnología y electrónica", "Tech & Electronics", "devices", 3),
    ("deporte-y-ocio", "Deporte y ocio", "Sports & Leisure", "fitness_center", 4),
    ("bicicletas", "Bicicletas", "Bicycles", "pedal_bike", 5),
    ("hogar-y-jardin", "Hogar y jardín", "Home & Garden", "chair", 6),
    ("electrodomesticos", "Electrodomésticos", "Appliances", "kitchen", 7),
    ("cine-libros-y-musica", "Cine, libros y música", "Movies, Books & Music", "menu_book", 8),
    ("ninos-y-bebes", "Niños y bebés", "Kids & Babies", "child_friendly", 9),
    ("coleccionismo", "Coleccionismo", "Collectibles", "auto_awesome", 10),
    ("construccion-y-reformas", "Construcción y reformas", "Construction & DIY", "construction", 11),
    ("industria-y-agricultura", "Industria y agricultura", "Industry & Agriculture", "agriculture", 12),
)


class Category(models.Model):
    name = models.CharField(
        max_length=100,
        verbose_name=_("Category Name (ES)"),
        help_text=_("Primary category display name in Spanish"),
    )
    name_en = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name=_("Category Name (EN)"),
        help_text=_("Category display name in English"),
    )
    slug = models.SlugField(
        max_length=100,
        unique=True,
        verbose_name=_("Slug"),
        help_text=_("URL-safe category identifier"),
    )
    icon = models.CharField(
        max_length=60,
        blank=True,
        default="category",
        verbose_name=_("Material Icon"),
        help_text=_("Material Symbols Outlined icon name (e.g. pedal_bike, devices)"),
    )
    order = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Display Order"),
        help_text=_("Sorting order in storefront navigation"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this category is visible in the public storefront"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("Category")
        verbose_name_plural = _("Categories")

    def __str__(self):
        return self.localized_name

    @property
    def localized_name(self) -> str:
        lang = (get_language() or "es").lower()
        if lang.startswith("en") and self.name_en:
            return self.name_en
        return self.name

    def get_localized_name(self) -> str:
        return self.localized_name

    def save(self, *args, **kwargs):
        if not self.slug and self.name:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class StorefrontConfiguration(models.Model):
    store_name = models.CharField(
        max_length=120,
        default="Rápido Pack",
        verbose_name=_("Store Name"),
    )
    store_domain = models.CharField(
        max_length=120,
        default="rapidopack.es",
        verbose_name=_("Store Domain"),
    )
    tagline_es = models.CharField(
        max_length=255,
        default="Tu tienda de segunda mano y oportunidad en Alfafar (Valencia) y online",
        verbose_name=_("Tagline (ES)"),
    )
    tagline_en = models.CharField(
        max_length=255,
        default="Your curated secondhand & opportunity store in Alfafar (Valencia) and online",
        verbose_name=_("Tagline (EN)"),
    )
    whatsapp_number = models.CharField(
        max_length=30,
        default="34600000000",
        verbose_name=_("WhatsApp Phone Number"),
        help_text=_("International format with country code, e.g. 34600000000"),
    )
    store_address = models.CharField(
        max_length=255,
        default="Carrer del Comte Ronrée, 8, 46910 Alfafar, Valencia",
        verbose_name=_("Physical Store Address"),
    )
    maps_url = models.URLField(
        max_length=500,
        default="https://maps.google.com/?q=Carrer+del+Comte+Ronr%C3%A9e+8+Alfafar",
        validators=[HTTP_URL_VALIDATOR],
        verbose_name=_("Google Maps URL"),
    )
    opening_hours_es = models.CharField(
        max_length=255,
        default="Lunes a Viernes de 9:30 a 20:00 h · Sábados de 10:00 a 15:00 h",
        verbose_name=_("Opening Hours (ES)"),
    )
    opening_hours_en = models.CharField(
        max_length=255,
        default="Mon–Fri 9:30–20:00 · Sat 10:00–15:00",
        verbose_name=_("Opening Hours (EN)"),
    )
    contact_email = models.EmailField(
        default="info@rapidopack.es",
        verbose_name=_("Contact Email"),
    )
    company_nif = models.CharField(
        max_length=40,
        blank=True,
        default="",
        verbose_name=_("Company NIF / CIF"),
        help_text=_("Tax identification number for legal notice (optional)"),
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Storefront Configuration")
        verbose_name_plural = _("Storefront Configuration")

    def __str__(self):
        return f"{self.store_name} ({self.store_domain})"

    @property
    def clean_whatsapp_number(self) -> str:
        digits = "".join(ch for ch in (self.whatsapp_number or "") if ch.isdigit())
        return digits or "34600000000"

    @property
    def localized_tagline(self) -> str:
        lang = (get_language() or "es").lower()
        if lang.startswith("en") and self.tagline_en:
            return self.tagline_en
        return self.tagline_es

    @property
    def localized_opening_hours(self) -> str:
        lang = (get_language() or "es").lower()
        if lang.startswith("en") and self.opening_hours_en:
            return self.opening_hours_en
        return self.opening_hours_es

    @property
    def domain(self) -> str:
        return self.store_domain

    @property
    def address(self) -> str:
        return self.store_address

    @property
    def map_url(self) -> str:
        return self.maps_url

    @property
    def opening_hours(self) -> str:
        return self.localized_opening_hours

    @property
    def hero_title(self) -> str:
        return self.localized_tagline

    @property
    def hero_subtitle(self) -> str:
        lang = (get_language() or "es").lower()
        if lang.startswith("en"):
            return "Unique items inspected in detail. Free pickup at our Alfafar store or protected shipping via Wallapop and Vinted."
        return "Artículos únicos revisados al detalle. Recoge gratis en nuestra tienda de Alfafar o compra con envío protegido en Wallapop y Vinted."

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class OrganizationApprovalStatus(models.TextChoices):
    APPROVED = "approved", _("Approved")
    PENDING = "pending", _("Pending Approval")
    SUSPENDED = "suspended", _("Suspended")


class OrganizationRole(models.TextChoices):
    OWNER = "owner", _("Owner")
    MANAGER = "manager", _("Manager")
    ASSISTANT = "assistant", _("Assistant")


class MonthlyVolumeTier(models.TextChoices):
    LESS_THAN_15 = "less_than_15", _("Less than 15 products/month")
    BETWEEN_15_AND_50 = "15_to_50", _("15 to 50 products/month")
    MORE_THAN_50 = "more_than_50", _("More than 50 products/month")


DEFAULT_ORG_SLUG = "rapido-pack"


class Organization(models.Model):
    name = models.CharField(
        max_length=150,
        verbose_name=_("Organization Name"),
    )
    slug = models.SlugField(
        max_length=160,
        unique=True,
        blank=True,
        verbose_name=_("Slug"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
    )
    approval_status = models.CharField(
        max_length=20,
        choices=OrganizationApprovalStatus.choices,
        default=OrganizationApprovalStatus.APPROVED,
        db_index=True,
        verbose_name=_("Approval Status"),
    )
    is_internal_store = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Is Internal Store"),
        help_text=_("True exclusively for Tenant #1 (Rápido Pack physical store)"),
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_organizations",
        verbose_name=_("Owner"),
    )
    monthly_volume_tier = models.CharField(
        max_length=20,
        choices=MonthlyVolumeTier.choices,
        blank=True,
        default="",
        db_index=True,
        verbose_name=_("Monthly Product Volume"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["id"]
        verbose_name = _("Organization")
        verbose_name_plural = _("Organizations")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug and self.name:
            base_slug = slugify(self.name)[:140] or "workspace"
            candidate = base_slug
            suffix = 2
            while Organization.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base_slug[:130]}-{suffix}"
                suffix += 1
            self.slug = candidate
        super().save(*args, **kwargs)


class OrganizationMembership(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name=_("Organization"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="org_memberships",
        verbose_name=_("User"),
    )
    role = models.CharField(
        max_length=20,
        choices=OrganizationRole.choices,
        default=OrganizationRole.OWNER,
        db_index=True,
        verbose_name=_("Role"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))

    class Meta:
        ordering = ["organization_id", "id"]
        verbose_name = _("Organization Membership")
        verbose_name_plural = _("Organization Memberships")
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"],
                name="unique_org_user_membership",
            )
        ]

    def __str__(self):
        return f"{self.user} @ {self.organization} ({self.role})"


def get_default_organization() -> Organization:
    """
    Returns Tenant #1 (the internal Rápido Pack organization), creating it idempotently
    if not yet present in the active database.
    """
    org = Organization.objects.filter(is_internal_store=True).order_by("id").first()
    if org is not None:
        return org
    org, created = Organization.objects.get_or_create(
        slug=DEFAULT_ORG_SLUG,
        defaults={
            "name": "Rápido Pack",
            "is_internal_store": True,
            "is_active": True,
            "approval_status": OrganizationApprovalStatus.APPROVED,
        },
    )
    if not created and not org.is_internal_store:
        org.is_internal_store = True
        org.save(update_fields=["is_internal_store"])
    return org


def get_default_organization_id() -> int:
    """
    Resolves Tenant #1's PK using minimal `id` column projection so historical
    migrations (such as `0033`) never fail when newer columns are added to `Organization`.
    """
    org_id = (
        Organization.objects.filter(is_internal_store=True)
        .order_by("id")
        .values_list("id", flat=True)
        .first()
    )
    if org_id is not None:
        return int(org_id)
    org_id = Organization.objects.filter(slug=DEFAULT_ORG_SLUG).values_list("id", flat=True).first()
    if org_id is not None:
        return int(org_id)
    return get_default_organization().pk


class Provider(models.Model):
    """
    Represents a commercial origin or supplier for pallets and standalone products
    (e.g. liquidation wholesalers or the built-in in-store walk-in buyout origin).
    """

    WALK_IN_DEFAULT_SLUG = "compra-en-tienda-particular"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="providers",
        default=get_default_organization_id,
        verbose_name=_("Organization"),
    )
    name = models.CharField(
        max_length=120,
        verbose_name=_("Provider Name"),
        help_text=_("Supplier, liquidator, or acquisition origin name"),
    )
    slug = models.SlugField(
        max_length=120,
        blank=True,
        verbose_name=_("Slug"),
        help_text=_("URL-safe unique identifier (auto-generated if left blank)"),
    )
    provider_type = models.CharField(
        max_length=20,
        choices=ProviderType.choices,
        default=ProviderType.WHOLESALER,
        db_index=True,
        verbose_name=_("Origin Type"),
        help_text=_("Classification of acquisition channel"),
    )
    contact_info = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name=_("Contact Info"),
        help_text=_("Optional phone, email, or warehouse location (Manager only)"),
    )
    notes = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Notes"),
        help_text=_("Optional commercial terms, invoice, or supplier notes"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this origin appears in mobile intake and staging selectors"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_providers",
        verbose_name=_("Created By"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("Updated At"),
    )

    class Meta:
        ordering = ["name"]
        verbose_name = _("Provider")
        verbose_name_plural = _("Providers")
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_provider_name",
            ),
            models.UniqueConstraint(
                fields=["organization", "slug"],
                name="unique_org_provider_slug",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def type_icon(self) -> str:
        if self.provider_type == ProviderType.WALK_IN:
            return "🏪"
        if self.provider_type == ProviderType.WHOLESALER:
            return "🏢"
        return "🏷️"

    _DEFAULT_WALKIN_NOTES_SEEDS = frozenset({
        "Built-in origin for walk-in in-store individual buyouts (seller details recorded per item).",
        "Origen predeterminado para compras directas en tienda o a particulares.",
    })

    @property
    def localized_notes(self) -> str:
        notes = (self.notes or "").strip()
        if self.slug == self.WALK_IN_DEFAULT_SLUG and notes in self._DEFAULT_WALKIN_NOTES_SEEDS:
            return str(_("Built-in origin for walk-in in-store individual buyouts (seller details recorded per item)."))
        return self.notes

    @property
    def display_label(self) -> str:
        return f"{self.type_icon} {self.name}"

    def save(self, *args, **kwargs):
        if not self.organization_id:
            self.organization_id = get_default_organization_id()
        if not self.slug and self.name:
            base_slug = slugify(self.name)[:110] or "provider"
            candidate = base_slug
            suffix = 2
            while (
                Provider.objects.filter(organization_id=self.organization_id, slug=candidate)
                .exclude(pk=self.pk)
                .exists()
            ):
                candidate = f"{base_slug[:100]}-{suffix}"
                suffix += 1
            self.slug = candidate
        super().save(*args, **kwargs)


class Pallet(models.Model):
    """
    Represents an acquired liquidation pallet or inventory lot.
    """
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="pallets",
        default=get_default_organization_id,
        verbose_name=_("Organization"),
    )
    number = models.PositiveIntegerField(
        db_index=True,
        verbose_name=_("Pallet Number"),
        help_text=_("Sequential pallet identification number"),
    )
    provider = models.ForeignKey(
        "Provider",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="pallets",
        verbose_name=_("Provider"),
        help_text=_("Commercial supplier or origin that delivered this pallet"),
    )
    received_date = models.DateField(
        default=timezone.localdate,
        db_index=True,
        verbose_name=_("Received Date"),
        help_text=_("Date when the pallet arrived at the warehouse"),
    )
    purchase_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("9999999.99")),
        ],
        verbose_name=_("Purchase Price (€)"),
        help_text=_("Acquisition cost paid for the pallet"),
    )
    estimated_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("9999999.99")),
        ],
        verbose_name=_("Estimated Value (€)"),
        help_text=_("Estimated total retail or resale value of the pallet"),
    )
    notes = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Notes"),
        help_text=_("Optional supplier, manifest, or condition notes"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_pallets",
        verbose_name=_("Created By"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("Updated At"),
    )

    class Meta:
        ordering = ["-number"]
        verbose_name = _("Pallet")
        verbose_name_plural = _("Pallets")
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "number"],
                name="unique_org_pallet_number",
            )
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._initial_provider_id = self.__dict__.get("provider_id")

    def __str__(self):
        return f"{_('Pallet #')}{self.number} ({self.received_date})"

    @property
    def display_name(self) -> str:
        return f"{_('Pallet #')}{self.number} ({self.received_date})"

    def save(self, *args, **kwargs):
        if not self.organization_id:
            if self.provider_id and self.provider:
                self.organization_id = self.provider.organization_id
            else:
                self.organization_id = get_default_organization_id()
        is_adding = self._state.adding
        initial_provider_id = getattr(self, "_initial_provider_id", None)
        update_fields = kwargs.get("update_fields")
        provider_saved = update_fields is None or bool({"provider", "provider_id"} & set(update_fields))
        with transaction.atomic():
            super().save(*args, **kwargs)
            if not is_adding and provider_saved and self.provider_id != initial_provider_id:
                Product.objects.filter(pallet_id=self.pk).update(provider_id=self.provider_id)
        if provider_saved:
            self._initial_provider_id = self.provider_id


_deleting_product_pks = ContextVar("deleting_product_pks", default=frozenset())


def is_product_deleting(pk) -> bool:
    if not pk:
        return False
    return pk in _deleting_product_pks.get()


def mark_product_deleting(pk):
    current = _deleting_product_pks.get()
    return _deleting_product_pks.set(current | {pk})


def unmark_product_deleting(token):
    _deleting_product_pks.reset(token)


class ProductQuerySet(models.QuerySet):
    def delete(self):
        pks = set(self.values_list("pk", flat=True))
        current = _deleting_product_pks.get()
        token = _deleting_product_pks.set(current | pks)
        try:
            return super().delete()
        finally:
            _deleting_product_pks.reset(token)

    def for_organization(self, organization):
        if organization is None:
            return self.none()
        org_id = organization.pk if hasattr(organization, "pk") else organization
        return self.filter(organization_id=org_id)

    def public_visible(self):
        seven_days_ago = timezone.now() - timedelta(days=7)
        return (
            self.filter(
                organization__is_internal_store=True,
                is_deleted=False,
                is_public=True,
                sale_price__gt=Decimal("0.00"),
            )
            .exclude(ai_title="")
            .filter(
                models.Q(status__in=[ProductStatus.READY, ProductStatus.PUBLISHED], is_sold=False)
                | models.Q(status=ProductStatus.SOLD, is_sold=True, sold_at__gte=seven_days_ago)
            )
        )


class Product(models.Model):
    objects = ProductQuerySet.as_manager()

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="products",
        default=get_default_organization_id,
        verbose_name=_("Organization"),
    )

    raw_note = models.TextField(
        blank=True,
        default="",
        help_text=_("Original raw field note taken during intake")
    )
    ai_title = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text=_("AI-generated marketplace title")
    )
    ai_description = models.TextField(
        blank=True,
        default="",
        help_text=_("AI-generated marketplace listing description")
    )
    sale_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("9999999.99")),
        ],
        help_text=_("Sale price in Euros (€)")
    )
    estimated_retail_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("9999999.99")),
        ],
        verbose_name=_("Estimated Retail Price (€)"),
        help_text=_("Estimated original retail price when new (MSRP)"),
    )
    estimated_resale_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("9999999.99")),
        ],
        verbose_name=_("Estimated Resale Price (€)"),
        help_text=_("Estimated secondhand market resale value"),
    )
    category = models.ForeignKey(
        "Category",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
        verbose_name=_("Category"),
        help_text=_("Marketplace product category"),
    )
    pallet = models.ForeignKey(
        "Pallet",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
        verbose_name=_("Pallet"),
        help_text=_("Origin liquidation pallet to which this product belongs"),
    )
    provider = models.ForeignKey(
        "Provider",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
        verbose_name=_("Provider"),
        help_text=_("Commercial origin provider (auto-synced from pallet when assigned)"),
    )
    acquisition_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("9999999.99")),
        ],
        verbose_name=_("Acquisition Cost (€)"),
        help_text=_("Individual purchase cost for non-pallet items (Manager only)"),
    )
    condition = models.CharField(
        max_length=30,
        choices=ProductCondition.choices,
        blank=True,
        default="",
        db_index=True,
        verbose_name=_("Condition"),
        help_text=_("Physical condition state of the item"),
    )
    is_public = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Visible in Public Storefront"),
        help_text=_("Whether this item is visible in the public storefront when Ready/Published"),
    )
    is_featured = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Featured (⭐)"),
        help_text=_("Highlight this item with a Featured badge and priority placement"),
    )
    is_reserved = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Reserved (⏳)"),
        help_text=_("Temporarily hold this item as Reserved in the public storefront"),
    )
    reserved_until = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Reserved Until"),
        help_text=_("Optional expiration timestamp for reservation hold"),
    )
    views_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Public Views"),
        help_text=_("Number of public detail page views"),
    )
    whatsapp_clicks = models.PositiveIntegerField(
        default=0,
        verbose_name=_("WhatsApp Clicks"),
        help_text=_("Number of outbound WhatsApp inquiry clicks"),
    )
    status = models.CharField(
        max_length=20,
        choices=ProductStatus.choices,
        default=ProductStatus.DRAFT,
        db_index=True,
        verbose_name=_("Status"),
        help_text=_("Current lifecycle status of the product"),
    )
    is_sold = models.BooleanField(
        default=False,
        db_index=True,
        help_text=_("Whether the product has been sold")
    )
    sold_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text=_("Timestamp when marked as sold")
    )
    sold_channel_type = models.CharField(
        max_length=20,
        choices=SaleChannelType.choices,
        blank=True,
        default="",
        db_index=True,
        verbose_name=_("Sale Channel Type"),
        help_text=_("Commercial channel through which the product was sold"),
    )
    sold_marketplace = models.ForeignKey(
        "MarketplaceSite",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sold_products",
        verbose_name=_("Sold Marketplace"),
        help_text=_("Marketplace platform where the sale occurred"),
    )
    sold_channel_notes = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name=_("Sale Reference / Notes"),
        help_text=_("Optional ticket number, order ID, or buyer reference"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_products"
    )
    batch_session = models.ForeignKey(
        "IntakeBatchSession",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
        verbose_name=_("Intake Batch Session"),
        help_text=_("The intake uploading session in which this product was cataloged"),
    )
    is_deleted = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Erased / Deleted"),
        help_text=_("Whether the product is disabled and moved to the erased trash category"),
    )
    deleted_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Deleted At"),
        help_text=_("Timestamp when product was moved to trash"),
    )
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deleted_products",
        verbose_name=_("Deleted By"),
        help_text=_("User who moved the product to trash"),
    )
    needs_platform_sync = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Needs Platform Sync"),
        help_text=_("Whether edits were made after publication that need updating on external platforms"),
    )
    platform_sync_reasons = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Platform Sync Reasons"),
        help_text=_("List of change categories that triggered out-of-sync status"),
    )
    last_platform_synced_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Last Platform Synced At"),
        help_text=_("Timestamp when external platform listings were last marked as synchronized"),
    )
    compliance_status = models.CharField(
        max_length=20,
        choices=ComplianceVerdict.choices,
        default=ComplianceVerdict.APPROVED,
        db_index=True,
        verbose_name=_("Policy Compliance Status"),
        help_text=_("Advisory Terms & Conditions evaluation verdict"),
    )
    compliance_risk_score = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name=_("Compliance Risk Score (0-100)"),
        help_text=_("Numerical policy violation risk score from 0 (safe) to 100 (prohibited)"),
    )
    compliance_stage = models.CharField(
        max_length=30,
        choices=ComplianceStage.choices,
        default=ComplianceStage.STAGE_1_SAFE,
        verbose_name=_("Compliance Resolution Stage"),
        help_text=_("Pipeline stage that resolved the current compliance verdict"),
    )
    compliance_report = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Compliance Audit Report"),
        help_text=_("Structured Stage 1/Stage 2 compliance report, clause citations, platform matrix, and token savings telemetry"),
    )
    compliance_checked_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Compliance Checked At"),
        help_text=_("Timestamp of the most recent compliance check"),
    )
    ai_research_data = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("AI Web Research Data"),
        help_text=_(
            "Structured brand/model identification, technical specifications, and web reference sources from Gemini Google Search Grounding"
        ),
    )
    ai_policy_keywords = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("AI Policy Keywords"),
        help_text=_(
            "Canonical product-identifying keywords extracted by AI for ClauseGuard Stage 1 policy checks."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Product")
        verbose_name_plural = _("Products")

    def __str__(self):
        return self.display_title

    @property
    def display_title(self) -> str:
        ai_t = (self.ai_title or "").strip()
        if ai_t:
            return ai_t
        raw_n = (self.raw_note or "").strip()
        if raw_n:
            return raw_n[:40] + ("..." if len(raw_n) > 40 else "")
        return f"{_('Product')} #{self.pk or _('New')}"

    @property
    def sale_channel_display(self) -> str:
        """Return human-readable, localized representation of where the item was sold."""
        if not self.is_sold and self.status != ProductStatus.SOLD:
            return ""
        if self.sold_channel_type == SaleChannelType.IN_STORE:
            return str(_("In-Store"))
        if self.sold_channel_type == SaleChannelType.MARKETPLACE:
            if self.sold_marketplace:
                return self.sold_marketplace.name
            return str(_("Marketplace"))
        if self.sold_channel_type == SaleChannelType.OTHER:
            return str(_("Other"))
        return "-"

    @property
    def primary_image(self):
        prefetched = getattr(self, "_prefetched_objects_cache", None)
        if prefetched and "images" in prefetched:
            images = prefetched["images"]
            if not images:
                return None
            return min(images, key=lambda img: (img.order, img.id))
        return self.images.order_by("order", "id").first()

    @property
    def price(self):
        return self.sale_price

    @property
    def public_reference(self) -> str:
        if not self.pk:
            return "Ref. #0000"
        return f"Ref. #{self.pk:04d}"

    @property
    def slug(self) -> str:
        base = slugify((self.ai_title or "").strip())[:80]
        return base or f"producto-{self.pk or 0}"

    def get_public_url(self) -> str:
        if not self.pk:
            return "/"
        try:
            return reverse("storefront:product_detail", kwargs={"slug": self.slug, "pk": self.pk})
        except NoReverseMatch:
            return f"/tienda/producto/{self.slug}-{self.pk}/"

    @property
    def total_marketplace_clicks(self) -> int:
        if not self.pk:
            return 0
        return sum(link.clicks_count for link in self.listing_links.all())

    @property
    def has_active_external_links(self) -> bool:
        return bool(self.pk and self.listing_links.filter(is_active=True).exists())

    def compute_lifecycle_status(self, preserve_manual_published: bool = False) -> str:
        """
        Calculates the lifecycle status according to business precedence:
        1. SOLD if marked sold
        2. BLOCKED if administratively blocked
        3. AWAITING_INFO if pending clarifications exist
        4. PUBLISHED if any active marketplace link is attached
        5. DRAFT if no title/description exists
        6. PRICE_PENDING if title and description exist but price is None or <= 0
        7. PUBLISHED if preserve_manual_published=True (store-exclusive live item)
        8. READY if title, description, and price > 0 exist
        """
        if self.is_sold:
            return ProductStatus.SOLD
        if self.status == ProductStatus.BLOCKED:
            return ProductStatus.BLOCKED
        if self.pk and self.clarifications.filter(status=ClarificationStatus.PENDING).exists():
            return ProductStatus.AWAITING_INFO
        if self.has_active_external_links:
            return ProductStatus.PUBLISHED

        has_title = bool((self.ai_title or "").strip())
        has_description = bool((self.ai_description or "").strip())
        has_price = False
        if self.sale_price is not None:
            try:
                has_price = Decimal(str(self.sale_price)) > Decimal("0.00")
            except (ValueError, TypeError, ArithmeticError):
                has_price = False

        if not has_description or not has_title:
            return ProductStatus.DRAFT
        if not has_price:
            return ProductStatus.PRICE_PENDING
        if preserve_manual_published:
            return ProductStatus.PUBLISHED
        return ProductStatus.READY

    def sync_lifecycle_status(self, user=None, trigger=None, notes=None, commit=True):
        preserve_manual = (
            self.status == ProductStatus.PUBLISHED
            and trigger != "marketplace_link_removed"
        )
        computed = self.compute_lifecycle_status(preserve_manual_published=preserve_manual)
        if self.status != computed:
            self.status = computed
            self.is_sold = (computed == ProductStatus.SOLD)
            if user is not None:
                self._changed_by = user
            if trigger is not None:
                self._status_trigger = trigger
            if notes is not None:
                self._status_notes = notes
            if commit:
                self.save(update_fields=["status", "is_sold"])
        return self.status

    @property
    def platform_sync_reason_badges(self) -> list[dict]:
        """
        Returns localized metadata for currently pending out-of-sync reasons.
        """
        if not self.needs_platform_sync:
            return []

        meta = {
            PlatformSyncReason.PHOTOS: {"code": "photos", "icon": "📷", "label": _("Photos")},
            PlatformSyncReason.TITLE: {"code": "title", "icon": "🏷️", "label": _("Title")},
            PlatformSyncReason.DESCRIPTION: {"code": "description", "icon": "📝", "label": _("Description")},
            PlatformSyncReason.PRICE: {"code": "price", "icon": "💰", "label": _("Price")},
            PlatformSyncReason.OTHER: {"code": "other", "icon": "📌", "label": _("Other")},
        }
        reasons = self.platform_sync_reasons or []
        if not reasons:
            return [meta[PlatformSyncReason.OTHER]]
        return [meta[r] for r in reasons if r in meta]

    def add_platform_sync_reasons(self, *reasons: str, user=None, commit=True):
        """
        Accumulates one or more change reasons into self.platform_sync_reasons
        in canonical order without duplicates, sets needs_platform_sync = True,
        and saves the product if commit=True.
        """
        if self.is_sold or self.status == ProductStatus.SOLD:
            return

        if not self.has_active_external_links:
            return

        canonical_order = [
            PlatformSyncReason.PHOTOS,
            PlatformSyncReason.TITLE,
            PlatformSyncReason.DESCRIPTION,
            PlatformSyncReason.PRICE,
            PlatformSyncReason.OTHER,
        ]
        existing = set(self.platform_sync_reasons or [])
        for r in reasons:
            if r in canonical_order:
                existing.add(r)

        self.platform_sync_reasons = [r for r in canonical_order if r in existing]
        self.needs_platform_sync = True
        if commit and self.pk:
            self.save(
                update_fields=["needs_platform_sync", "platform_sync_reasons"],
                changed_by=user,
            )

    def mark_platform_synced(self, user=None, commit=True):
        """
        Clears the needs_platform_sync flag, sets last_platform_synced_at, and records an audit log entry.
        """
        cleared_reasons = list(self.platform_sync_reasons or [])
        self.needs_platform_sync = False
        self.platform_sync_reasons = []
        self.last_platform_synced_at = timezone.now()
        self._clearing_platform_sync = True
        acting_user = user if (user and getattr(user, "is_authenticated", False)) else None
        if commit:
            self.save(
                update_fields=["needs_platform_sync", "platform_sync_reasons", "last_platform_synced_at"],
                changed_by=acting_user,
            )
        self._clearing_platform_sync = False

        reason_labels = []
        meta = {
            PlatformSyncReason.PHOTOS: str(_("Photos")),
            PlatformSyncReason.TITLE: str(_("Title")),
            PlatformSyncReason.DESCRIPTION: str(_("Description")),
            PlatformSyncReason.PRICE: str(_("Price")),
            PlatformSyncReason.OTHER: str(_("Other")),
        }
        for r in cleared_reasons:
            if r in meta:
                reason_labels.append(meta[r])
            else:
                reason_labels.append(str(r))

        notes = "Marketplace listings verified as synchronized"
        if reason_labels:
            notes += f" (Resolved: {', '.join(reason_labels)})"

        try:
            log_status_change(
                product=self,
                from_status=self.status,
                to_status=self.status,
                user=acting_user,
                trigger="platform_sync_cleared",
                notes=notes,
            )
        except Exception:
            pass

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._initial_status = self.__dict__.get("status")
        self._initial_is_sold = self.__dict__.get("is_sold")
        self._initial_sale_price = self.__dict__.get("sale_price")
        self._initial_raw_note = self.__dict__.get("raw_note")
        self._initial_ai_title = self.__dict__.get("ai_title")
        self._initial_ai_description = self.__dict__.get("ai_description")
        self._initial_category_id = self.__dict__.get("category_id")
        self._initial_ai_policy_keywords = list(self.__dict__.get("ai_policy_keywords") or [])
        self._initial_is_reserved = self.__dict__.get("is_reserved")
        self._initial_needs_platform_sync = self.__dict__.get("needs_platform_sync")
        self._initial_platform_sync_reasons = list(self.__dict__.get("platform_sync_reasons") or [])
        self._previous_needs_platform_sync = None
        self._changed_by = None
        self._status_trigger = None
        self._status_notes = None
        self._skip_auto_compliance = False

    @property
    def is_compliance_flagged(self) -> bool:
        return self.compliance_status in (ComplianceVerdict.MANUAL_REVIEW, ComplianceVerdict.REJECTED)

    @property
    def compliance_platform_list(self) -> list[dict]:
        matrix = (self.compliance_report or {}).get("platform_matrix") or {}
        if isinstance(matrix, dict):
            return list(matrix.values())
        return []

    @property
    def compliance_matched_clauses(self) -> list[dict]:
        clauses = (self.compliance_report or {}).get("matched_clauses") or []
        if not isinstance(clauses, list):
            return []
        lang = (get_language() or "es").lower()
        is_en = lang.startswith("en")
        localized = []
        for item in clauses:
            if not isinstance(item, dict):
                continue
            entry = dict(item)
            if is_en:
                entry["title"] = item.get("title_en") or item.get("title") or item.get("title_es") or ""
                if item.get("explanation_en"):
                    entry["explanation"] = item["explanation_en"]
            else:
                entry["title"] = item.get("title_es") or item.get("title") or item.get("title_en") or ""
                if item.get("explanation_es"):
                    entry["explanation"] = item["explanation_es"]
            localized.append(entry)
        return localized

    @property
    def compliance_telemetry(self) -> dict:
        telemetry = (self.compliance_report or {}).get("telemetry") or {}
        return telemetry if isinstance(telemetry, dict) else {}

    @property
    def compliance_summary_localized(self) -> str:
        report = self.compliance_report or {}
        if not isinstance(report, dict):
            return ""
        lang = (get_language() or "es").lower()
        key = "summary_en" if lang.startswith("en") else "summary_es"
        return str(report.get(key) or report.get("summary") or "")

    _COMPLIANCE_FIELDS = (
        "compliance_status",
        "compliance_risk_score",
        "compliance_stage",
        "compliance_report",
        "compliance_checked_at",
    )

    def apply_compliance_result(
        self,
        result: dict,
        *,
        commit: bool = False,
        update_fields: list[str] | set[str] | None = None,
    ) -> list[str]:
        """Applies a Stage 1 or Stage 2 compliance payload consistently onto this Product."""
        self.compliance_status = result.get("verdict", ComplianceVerdict.APPROVED)
        self.compliance_risk_score = result.get("risk_score", 0)
        self.compliance_stage = result.get("stage", self.compliance_stage)
        self.compliance_report = result.get("report") or {}
        self.compliance_checked_at = timezone.now()

        fields = list(dict.fromkeys([*(update_fields or ()), *self._COMPLIANCE_FIELDS]))
        if commit:
            self.save(skip_auto_compliance=True, update_fields=fields)
        return fields

    def _infer_status_trigger(self, from_status: str, to_status: str) -> str:
        if to_status == ProductStatus.SOLD:
            return "marked_sold"
        if from_status == ProductStatus.SOLD:
            return "reverted_unsold"
        if to_status == ProductStatus.BLOCKED:
            return "blocked"
        if from_status == ProductStatus.BLOCKED:
            return "unblocked"
        if to_status == ProductStatus.AWAITING_INFO:
            return "clarification_opened"
        if from_status == ProductStatus.AWAITING_INFO:
            return "clarification_resolved"
        if to_status == ProductStatus.PUBLISHED:
            return "marketplace_link_added" if self.has_active_external_links else "published_store_exclusive"
        if from_status == ProductStatus.PUBLISHED and to_status != ProductStatus.SOLD:
            return "marketplace_link_removed"
        if to_status == ProductStatus.PRICE_PENDING:
            return "description_added"
        if to_status == ProductStatus.READY:
            return "price_assigned" if from_status == ProductStatus.PRICE_PENDING else "ready"
        if to_status == ProductStatus.DRAFT:
            return "draft"
        return "status_updated"

    @property
    def origin_display(self) -> str:
        if self.pallet_id and self.pallet:
            if self.provider_id and self.provider:
                return f"{_('Pallet #')}{self.pallet.number} · {self.provider.name}"
            return f"{_('Pallet #')}{self.pallet.number}"
        if self.provider_id and self.provider:
            return self.provider.name
        return ""

    def save(self, *args, changed_by=None, trigger=None, notes=None, skip_auto_compliance=False, **kwargs):
        update_fields_arg = kwargs.get("update_fields")
        # Golden Sync Invariant: pallet-assigned products inherit pallet.provider when origin fields may be written
        if self.pallet_id and (
            update_fields_arg is None
            or bool({"pallet", "pallet_id", "provider", "provider_id"} & set(update_fields_arg))
        ):
            prev_provider_id = self.provider_id
            cached_pallet = self._state.fields_cache.get("pallet")
            if cached_pallet is not None and cached_pallet.pk == self.pallet_id:
                new_provider_id = cached_pallet.provider_id
            else:
                new_provider_id = (
                    Pallet.objects.filter(pk=self.pallet_id)
                    .values_list("provider_id", flat=True)
                    .first()
                )
            self.provider_id = new_provider_id
            if new_provider_id != prev_provider_id:
                self._state.fields_cache.pop("provider", None)
            if update_fields_arg is not None:
                uf = set(update_fields_arg)
                if "pallet" in uf or "pallet_id" in uf:
                    uf.add("provider")
                    update_fields_arg = list(uf)
                    kwargs["update_fields"] = update_fields_arg

        if not self.organization_id:
            if self.pallet_id:
                cached_pallet = self._state.fields_cache.get("pallet")
                if cached_pallet is not None and cached_pallet.pk == self.pallet_id:
                    self.organization_id = cached_pallet.organization_id
                else:
                    self.organization_id = Pallet.objects.filter(pk=self.pallet_id).values_list("organization_id", flat=True).first()
            elif self.provider_id:
                cached_provider = self._state.fields_cache.get("provider")
                if cached_provider is not None and cached_provider.pk == self.provider_id:
                    self.organization_id = cached_provider.organization_id
                else:
                    self.organization_id = Provider.objects.filter(pk=self.provider_id).values_list("organization_id", flat=True).first()
            if not self.organization_id:
                self.organization_id = get_default_organization_id()

        initial_status = getattr(self, "_initial_status", None)
        initial_is_sold = getattr(self, "_initial_is_sold", None)
        is_adding = self._state.adding
        raw_note_changed = (self.raw_note or "") != (getattr(self, "_initial_raw_note", None) or "")
        title_changed_for_compliance = (self.ai_title or "") != (getattr(self, "_initial_ai_title", None) or "")
        desc_changed_for_compliance = (self.ai_description or "") != (getattr(self, "_initial_ai_description", None) or "")
        category_changed_for_compliance = self.category_id != getattr(self, "_initial_category_id", None)
        policy_keywords_changed = list(self.ai_policy_keywords or []) != list(
            getattr(self, "_initial_ai_policy_keywords", None) or []
        )
        compliance_fields_updated = (
            update_fields_arg is None
            or any(
                f in {"raw_note", "ai_title", "ai_description", "ai_policy_keywords", "category", "category_id"}
                for f in update_fields_arg
            )
        )
        should_run_stage1_compliance = (
            not skip_auto_compliance
            and not getattr(self, "_skip_auto_compliance", False)
            and (
                is_adding
                or (
                    compliance_fields_updated
                    and (
                        raw_note_changed
                        or title_changed_for_compliance
                        or desc_changed_for_compliance
                        or policy_keywords_changed
                        or category_changed_for_compliance
                    )
                )
            )
        )

        if is_adding:
            if self.is_sold or self.status == ProductStatus.SOLD:
                self.status = ProductStatus.SOLD
                self.is_sold = True
            elif self.status == ProductStatus.BLOCKED:
                self.is_sold = False
            elif self.status == ProductStatus.AWAITING_INFO:
                self.is_sold = False
            else:
                self.status = self.compute_lifecycle_status(
                    preserve_manual_published=(self.status == ProductStatus.PUBLISHED)
                )
                self.is_sold = (self.status == ProductStatus.SOLD)
        else:
            status_changed = self.status != initial_status
            is_sold_changed = self.is_sold != initial_is_sold

            if (
                self.has_active_external_links
                and not self.is_sold
                and self.status != ProductStatus.SOLD
                and not getattr(self, "_clearing_platform_sync", False)
            ):
                price_changed = self.sale_price != getattr(self, "_initial_sale_price", None)
                title_changed = (self.ai_title or "") != (getattr(self, "_initial_ai_title", None) or "")
                desc_changed = (self.ai_description or "") != (getattr(self, "_initial_ai_description", None) or "")
                reserved_changed = getattr(self, "is_reserved", False) != getattr(self, "_initial_is_reserved", False)

                detected_reasons = []
                if price_changed:
                    detected_reasons.append(PlatformSyncReason.PRICE)
                if title_changed:
                    detected_reasons.append(PlatformSyncReason.TITLE)
                if desc_changed:
                    detected_reasons.append(PlatformSyncReason.DESCRIPTION)
                if reserved_changed:
                    detected_reasons.append(PlatformSyncReason.OTHER)

                if detected_reasons:
                    canonical_order = [
                        PlatformSyncReason.PHOTOS,
                        PlatformSyncReason.TITLE,
                        PlatformSyncReason.DESCRIPTION,
                        PlatformSyncReason.PRICE,
                        PlatformSyncReason.OTHER,
                    ]
                    existing = set(self.platform_sync_reasons or [])
                    existing.update(detected_reasons)
                    self.platform_sync_reasons = [r for r in canonical_order if r in existing]
                    self.needs_platform_sync = True

            if status_changed:
                if self.status == ProductStatus.SOLD:
                    self.is_sold = True
                elif self.status in (ProductStatus.BLOCKED, ProductStatus.AWAITING_INFO):
                    self.is_sold = False
                else:
                    self.is_sold = False
                    self.status = self.compute_lifecycle_status(
                        preserve_manual_published=(self.status == ProductStatus.PUBLISHED)
                    )
            elif is_sold_changed:
                if self.is_sold:
                    self.status = ProductStatus.SOLD
                else:
                    self.status = self.compute_lifecycle_status()
            else:
                if self.status == ProductStatus.SOLD:
                    self.is_sold = True
                elif self.status == ProductStatus.BLOCKED:
                    self.is_sold = False
                elif self.status == ProductStatus.AWAITING_INFO:
                    self.is_sold = False
                    if self.pk and not self.clarifications.filter(status=ClarificationStatus.PENDING, is_direct_note=False).exists():
                        self.status = self.compute_lifecycle_status()
                else:
                    self.status = self.compute_lifecycle_status(
                        preserve_manual_published=(self.status == ProductStatus.PUBLISHED)
                    )
                    self.is_sold = (self.status == ProductStatus.SOLD)

        if "update_fields" in kwargs and kwargs["update_fields"] is not None:
            fields = set(kwargs["update_fields"])
            fields.add("is_sold")
            fields.add("status")
            if getattr(self, "needs_platform_sync", False):
                fields.add("needs_platform_sync")
                fields.add("platform_sync_reasons")
            if "last_platform_synced_at" in fields:
                fields.add("last_platform_synced_at")
            if "platform_sync_reasons" in fields:
                fields.add("platform_sync_reasons")
            kwargs["update_fields"] = list(fields)

        if should_run_stage1_compliance and getattr(self, "organization_id", None):
            try:
                from .services.entitlements_service import has_feature

                org_for_policy = self.organization
                if org_for_policy is not None and not has_feature(org_for_policy, "initial_policy_check"):
                    should_run_stage1_compliance = False
            except Exception:
                logger.warning("Failed checking initial_policy_check entitlement for product %s", self.pk, exc_info=True)
                should_run_stage1_compliance = False

        if should_run_stage1_compliance:
            try:
                from .services.compliance_service import CATEGORY_FLAG_MAP, evaluate_stage1_local_for_product

                stage1 = evaluate_stage1_local_for_product(self)
                text_hash = (stage1.get("report") or {}).get("text_hash", "")
                cleared_hash = (self.compliance_report or {}).get("stage2_cleared_text_hash", "")
                cat_slug = self.category.slug.lower() if self.category_id and self.category and self.category.slug else ""
                cat_flag_codes = set(CATEGORY_FLAG_MAP.get(cat_slug, ()))
                has_category_violation = any(
                    m.get("code", "").upper() in cat_flag_codes or m.get("match_strength") == "category"
                    for m in ((stage1.get("report") or {}).get("matched_clauses") or [])
                )
                preserve_stage2_clearance = (
                    not is_adding
                    and not raw_note_changed
                    and not title_changed_for_compliance
                    and not desc_changed_for_compliance
                    and not policy_keywords_changed
                    and self.compliance_stage == ComplianceStage.STAGE_2_TARGETED
                    and self.compliance_status == ComplianceVerdict.APPROVED
                    and bool(cleared_hash)
                    and cleared_hash == text_hash
                    and not has_category_violation
                )
                if not preserve_stage2_clearance:
                    applied_fields = self.apply_compliance_result(stage1, commit=False)
                    if "update_fields" in kwargs and kwargs["update_fields"] is not None:
                        fields = set(kwargs["update_fields"])
                        fields.update(applied_fields)
                        kwargs["update_fields"] = list(fields)
            except Exception:
                logger.warning("Stage 1 auto-compliance check failed for product %s", self.pk, exc_info=True)

        self._previous_status = initial_status
        self._previous_needs_platform_sync = getattr(self, "_initial_needs_platform_sync", False)
        super().save(*args, **kwargs)

        from_status = None if is_adding else initial_status
        to_status = self.status

        if is_adding or from_status != to_status:
            effective_user = (
                changed_by
                or getattr(self, "_changed_by", None)
                or (self.created_by if is_adding else None)
                or get_current_user()
            )
            effective_trigger = (
                trigger
                or getattr(self, "_status_trigger", None)
                or ("intake" if is_adding else self._infer_status_trigger(from_status, to_status))
            )
            effective_notes = (
                notes
                or getattr(self, "_status_notes", None)
                or ""
            )
            if not effective_notes and to_status == ProductStatus.SOLD:
                note_parts = []
                if self.sold_channel_type:
                    note_parts.append(f"Sold via {self.sale_channel_display}")
                else:
                    note_parts.append("Marked sold")
                if self.sale_price is not None:
                    try:
                        note_parts.append(f"for €{Decimal(str(self.sale_price)):.2f}")
                    except Exception:
                        note_parts.append(f"for €{self.sale_price}")
                if self.sold_channel_notes:
                    note_parts.append(f"({self.sold_channel_notes})")
                effective_notes = " ".join(note_parts)
            try:
                log_status_change(
                    product=self,
                    from_status=from_status,
                    to_status=to_status,
                    user=effective_user,
                    trigger=effective_trigger,
                    notes=effective_notes,
                )
            except Exception:
                pass

        self._initial_status = self.status
        self._initial_is_sold = self.is_sold
        self._initial_sale_price = self.sale_price
        self._initial_raw_note = self.raw_note
        self._initial_ai_title = self.ai_title
        self._initial_ai_description = self.ai_description
        self._initial_category_id = self.category_id
        self._initial_ai_policy_keywords = list(self.ai_policy_keywords or [])
        self._initial_is_reserved = getattr(self, "is_reserved", False)
        self._initial_needs_platform_sync = self.needs_platform_sync
        self._initial_platform_sync_reasons = list(self.platform_sync_reasons or [])
        self._changed_by = None
        self._status_trigger = None
        self._status_notes = None
        self._skip_auto_compliance = False

    def mark_as_sold(
        self,
        price=None,
        user=None,
        channel_type=None,
        marketplace=None,
        notes=None,
        commit=True,
    ):
        self.is_sold = True
        self.status = ProductStatus.SOLD
        self.sold_at = timezone.now()
        self.is_reserved = False
        self.reserved_until = None
        if price is not None:
            self.sale_price = price
        if channel_type is not None:
            self.sold_channel_type = channel_type
        if marketplace is not None:
            self.sold_marketplace = marketplace
        if notes is not None:
            self.sold_channel_notes = notes
        if user is not None:
            self._changed_by = user
        self._status_trigger = "marked_sold"

        status_note_parts = []
        if self.sold_channel_type:
            status_note_parts.append(f"Sold via {self.sale_channel_display}")
        else:
            status_note_parts.append("Marked sold")
        if self.sale_price is not None:
            try:
                status_note_parts.append(f"for €{Decimal(str(self.sale_price)):.2f}")
            except Exception:
                status_note_parts.append(f"for €{self.sale_price}")
        if self.sold_channel_notes:
            status_note_parts.append(f"({self.sold_channel_notes})")
        self._status_notes = " ".join(status_note_parts)

        if commit:
            self.save(
                update_fields=[
                    "is_sold",
                    "status",
                    "sold_at",
                    "sale_price",
                    "is_reserved",
                    "reserved_until",
                    "sold_channel_type",
                    "sold_marketplace",
                    "sold_channel_notes",
                    "updated_at",
                ]
            )
    def mark_as_unsold(self, user=None, commit=True):
        self.is_sold = False
        self.status = self.compute_lifecycle_status()
        self.sold_at = None
        self.sold_channel_type = ""
        self.sold_marketplace = None
        self.sold_channel_notes = ""
        if user is not None:
            self._changed_by = user
        self._status_trigger = "reverted_unsold"
        if commit:
            self.save(
                update_fields=[
                    "is_sold",
                    "status",
                    "sold_at",
                    "sold_channel_type",
                    "sold_marketplace",
                    "sold_channel_notes",
                    "updated_at",
                ]
            )

    def soft_delete(self, user=None, reason="", commit=True):
        """
        Marks the product as soft-deleted and records an audit log entry.
        Preserves original lifecycle status (e.g. DRAFT, READY, SOLD) for seamless restoration.
        """
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.deleted_by = user if (user and getattr(user, "is_authenticated", False)) else None
        if user is not None:
            self._changed_by = user
        self._status_trigger = "soft_deleted"
        notes = f"Product moved to trash / erased: {reason}".strip(": ") if reason else "Product moved to trash / erased"
        self._status_notes = notes

        if commit:
            self.save(
                update_fields=[
                    "is_deleted",
                    "deleted_at",
                    "deleted_by",
                    "updated_at",
                ]
            )
        ProductStatusLog.objects.create(
            organization_id=self.organization_id,
            product=self,
            from_status=self.status,
            to_status=self.status,
            changed_by=self.deleted_by,
            trigger="soft_deleted",
            notes=notes,
        )

    def restore(self, user=None, commit=True):
        """
        Restores a soft-deleted product back to the active catalog in its previous status.
        """
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None
        if user is not None:
            self._changed_by = user
        self._status_trigger = "restored"
        notes = "Product restored from trash back to active catalog"
        self._status_notes = notes

        if commit:
            self.save(
                update_fields=[
                    "is_deleted",
                    "deleted_at",
                    "deleted_by",
                    "updated_at",
                ]
            )
        acting_user = user if (user and getattr(user, "is_authenticated", False)) else None
        ProductStatusLog.objects.create(
            organization_id=self.organization_id,
            product=self,
            from_status=self.status,
            to_status=self.status,
            changed_by=acting_user,
            trigger="restored",
            notes=notes,
        )

    def delete(self, *args, **kwargs):
        token = None
        if self.pk:
            token = mark_product_deleting(self.pk)
        try:
            return super().delete(*args, **kwargs)
        finally:
            if token is not None:
                unmark_product_deleting(token)




def product_image_upload_to(instance, filename: str) -> str:
    """
    Scopes product image uploads by tenant (`tenants/<org_id>/products/YYYY/MM/<filename>`),
    preserving clean separation in OCI Object Storage for GDPR purge and multi-tenancy.
    """
    now = timezone.now()
    org_id = None
    if getattr(instance, "product_id", None) and getattr(instance, "product", None):
        org_id = getattr(instance.product, "organization_id", None)
    if org_id:
        return f"tenants/{org_id}/products/{now:%Y/%m}/{filename}"
    return f"products/{now:%Y/%m}/{filename}"


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="images"
    )
    image = models.ImageField(upload_to=product_image_upload_to)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "created_at", "id"]
        verbose_name = _("Product Image")
        verbose_name_plural = _("Product Images")

    def __str__(self):
        return f"{_('Image')} #{self.pk or _('New')} - {_('Product')} #{self.product_id}"


class ThinkingLevel(models.TextChoices):
    MINIMAL = "minimal", _("Minimal (Near-Off — Auto-clamps to Low on Gemini 4 & 3.8)")
    LOW = "low", _("Low Effort — Fast & Cost-Efficient (Recommended)")
    MEDIUM = "medium", _("Medium Effort — Balanced Reasoning")
    HIGH = "high", _("High Effort — Deep Reasoning (Higher Token Cost)")


class AIPromptConfiguration(models.Model):
    LANGUAGE_CHOICES = [
        ("es", _("Spanish")),
        ("en", _("English")),
    ]

    language = models.CharField(
        max_length=10,
        choices=LANGUAGE_CHOICES,
        default="es",
        db_index=True,
        verbose_name=_("Language"),
        help_text=_("Target listing language")
    )
    model_name = models.CharField(
        max_length=64,
        default="gemini-4-hydrogen",
        verbose_name=_("Model Name"),
        help_text=_(
            "Primary Gemini model identifier (used for listing copywriting and as default for all other AI tasks)."
        ),
    )
    thinking_level = models.CharField(
        max_length=16,
        choices=ThinkingLevel.choices,
        default=ThinkingLevel.LOW,
        verbose_name=_("Thinking Effort Level"),
        help_text=_(
            "Controls internal reasoning token spend and latency. 'Low' is recommended to avoid "
            "overthinking and excess output token charges on Gemini 4 and 3.8 models."
        ),
    )
    intake_model_name = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name=_("Intake Vision Model Override"),
        help_text=_(
            "Optional model override for intake pre-flight identification. Leave blank to inherit Model Name."
        ),
    )
    compliance_model_name = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name=_("Compliance Check Model Override"),
        help_text=_(
            "Optional model override for ClauseGuard Stage 2 verification. Leave blank to inherit Model Name."
        ),
    )
    policy_sync_model_name = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name=_("Policy Sync Model Override"),
        help_text=_(
            "Optional model override for marketplace Terms & Conditions extraction. Leave blank to inherit Model Name."
        ),
    )
    temperature = models.FloatField(
        default=0.3,
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
        verbose_name=_("Temperature"),
        help_text=_("Sampling temperature between 0.0 and 1.0")
    )
    system_instruction = models.TextField(
        verbose_name=_("System Instruction"),
        help_text=_("Custom listing instructions, marketplace guidelines (Wallapop, Vinted, eBay), and tone of voice.")
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this configuration is actively used for listing generation.")
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["language", "-is_active", "-updated_at"]
        verbose_name = _("AI Prompt Configuration")
        verbose_name_plural = _("AI Prompt Configurations")

    def __str__(self):
        status = _("Active") if self.is_active else _("Inactive")
        return f"{self.get_language_display()} - {self.model_name} ({status})"

    def get_model_for_task(self, task: str = "copywriting") -> str:
        """Returns the effective model identifier for a task ('copywriting', 'intake', 'compliance', 'policy_sync')."""
        override_map = {
            "intake": self.intake_model_name,
            "compliance": self.compliance_model_name,
            "policy_sync": self.policy_sync_model_name,
        }
        candidate = (override_map.get(task) or "").strip()
        return candidate or (self.model_name or "gemini-4-hydrogen").strip()

    def clean(self):
        super().clean()
        if self.temperature is not None and not (0.0 <= self.temperature <= 1.0):
            from django.core.exceptions import ValidationError
            raise ValidationError({"temperature": _("Temperature must be between 0.0 and 1.0.")})

    def save(self, *args, **kwargs):
        self.full_clean()
        if self.is_active:
            # Option A: Automatic demotion of previous active configurations for the same language
            AIPromptConfiguration.objects.filter(
                language=self.language,
                is_active=True
            ).exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)


class MarketplaceSite(models.Model):
    name = models.CharField(
        max_length=100,
        unique=True,
        verbose_name=_("Site Name"),
        help_text=_("Marketplace platform name (e.g. Wallapop, Vinted, eBay, Milanuncios)"),
    )
    slug = models.SlugField(
        max_length=100,
        unique=True,
        blank=True,
        verbose_name=_("Slug"),
        help_text=_("Unique identifier slug for styling and programmatic reference"),
    )
    base_url = models.URLField(
        max_length=255,
        blank=True,
        default="",
        validators=[HTTP_URL_VALIDATOR],
        verbose_name=_("Base URL"),
        help_text=_("Base homepage URL of the marketplace (e.g. https://es.wallapop.com)"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this platform is actively offered when adding listing links"),
    )
    order = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Display Order"),
        help_text=_("Sorting order for displaying platforms in dropdowns and lists"),
    )
    policy_url = models.URLField(
        max_length=1000,
        blank=True,
        default="",
        validators=[HTTP_URL_VALIDATOR],
        verbose_name=_("Terms & Conditions URL"),
        help_text=_("Official platform Prohibited Items / T&C page URL for periodic policy sync"),
    )
    policy_raw_text = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Terms & Conditions Raw Text (Fallback)"),
        help_text=_("Paste platform policy text here if automated URL fetching is blocked by anti-bot protection"),
    )
    policy_content_hash = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name=_("Policy Content SHA-256 Hash"),
        help_text=_("SHA-256 hash of the last synced policy content to skip unchanged re-indexing"),
    )
    policy_last_synced_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Policy Last Synced At"),
        help_text=_("Timestamp when policy rules were last synced and indexed"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("Marketplace Site")
        verbose_name_plural = _("Marketplace Sites")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug and self.name:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class PolicyClause(models.Model):
    code = models.CharField(
        max_length=40,
        unique=True,
        db_index=True,
        verbose_name=_("Clause Code"),
        help_text=_("Unique policy clause identifier (e.g. GLB-101, VT-201, WP-301)"),
    )
    site = models.ForeignKey(
        MarketplaceSite,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="policy_clauses",
        verbose_name=_("Marketplace Site"),
        help_text=_("Target marketplace platform (leave blank for Global / Storefront rule)"),
    )
    category = models.CharField(
        max_length=80,
        default="General",
        verbose_name=_("Policy Category"),
        help_text=_("Domain category (e.g. Weapons, Medical Claims, Counterfeit, Hygiene)"),
    )
    severity = models.CharField(
        max_length=20,
        choices=PolicySeverity.choices,
        default=PolicySeverity.HIGH,
        db_index=True,
        verbose_name=_("Severity"),
    )
    title_es = models.CharField(
        max_length=200,
        verbose_name=_("Title (ES)"),
    )
    title_en = models.CharField(
        max_length=200,
        blank=True,
        default="",
        verbose_name=_("Title (EN)"),
    )
    description_es = models.TextField(
        verbose_name=_("Clause Text (ES)"),
    )
    description_en = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Clause Text (EN)"),
    )
    hard_block_keywords = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Hard-Block Keywords"),
        help_text=_("JSON list of strong trigger phrases in ES/EN for deterministic Stage 1 matching"),
    )
    weak_keywords = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Weak / Contextual Keywords"),
        help_text=_("Ambiguous single words in ES/EN that trigger caution (Manual Review) unless corroborated"),
    )
    exception_phrases = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Exception Phrases"),
        help_text=_("Benign compound phrases that suppress false-positive keyword matches"),
    )
    embedding_vector = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Cached Embedding Vector"),
        help_text=_("Cached semantic embedding vector computed from clause text"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["code"]
        verbose_name = _("Policy Clause")
        verbose_name_plural = _("Policy Clauses")

    def __str__(self):
        scope = self.site.name if self.site_id else str(_("Global / Storefront"))
        return f"[{self.code}] ({scope}) {self.localized_title}"

    def get_localized_title(self, language: str | None = None) -> str:
        lang = (language or get_language() or "es").lower()
        if lang.startswith("en") and self.title_en:
            return self.title_en
        return self.title_es or self.title_en

    def get_localized_description(self, language: str | None = None) -> str:
        lang = (language or get_language() or "es").lower()
        if lang.startswith("en") and self.description_en:
            return self.description_en
        return self.description_es or self.description_en

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    @property
    def localized_title(self) -> str:
        return self.get_localized_title()

    @property
    def localized_description(self) -> str:
        return self.get_localized_description()


@receiver(post_save, sender=PolicyClause)
@receiver(post_delete, sender=PolicyClause)
def invalidate_policy_clause_matcher_on_change(sender, **kwargs):
    from .services.compliance_service import invalidate_clause_matcher_cache

    invalidate_clause_matcher_cache()


class ProductListingLink(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="listing_links",
        verbose_name=_("Product"),
    )
    site = models.ForeignKey(
        MarketplaceSite,
        on_delete=models.CASCADE,
        related_name="product_links",
        verbose_name=_("Marketplace Site"),
    )
    url = models.URLField(
        max_length=1000,
        validators=[HTTP_URL_VALIDATOR],
        verbose_name=_("Listing URL"),
        help_text=_("Direct link to the active ad on the marketplace platform"),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active Listing"),
        help_text=_("Whether this listing is currently live"),
    )
    clicks_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Outbound Clicks"),
        help_text=_("Number of public clicks to this marketplace listing"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["site__order", "site__name"]
        verbose_name = _("Product Listing Link")
        verbose_name_plural = _("Product Listing Links")
        constraints = [
            models.UniqueConstraint(
                fields=["product", "site"],
                name="unique_product_site_link",
            )
        ]

    def __str__(self):
        return f"{self.site.name} - {self.product.display_title}"

    @property
    def platform(self) -> str:
        return (self.site.slug if self.site_id else "").lower()

    def get_platform_display(self) -> str:
        return self.site.name if self.site_id else ""


class ProductClarification(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="clarifications",
        verbose_name=_("Product"),
    )
    category = models.CharField(
        max_length=30,
        choices=ClarificationCategory.choices,
        default=ClarificationCategory.GENERAL,
        verbose_name=_("Category"),
        help_text=_("Area of clarification"),
    )
    is_direct_note = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Direct Note"),
        help_text=_("Indicates a direct clarification note rather than a pending manager doubt"),
    )
    question = models.TextField(
        max_length=2000,
        verbose_name=_("Question"),
        help_text=_("Question from manager regarding missing product details"),
    )
    asked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="asked_clarifications",
        verbose_name=_("Asked By"),
    )
    answer = models.TextField(
        max_length=3000,
        blank=True,
        default="",
        verbose_name=_("Answer"),
        help_text=_("Response from assistant"),
    )
    answered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="answered_clarifications",
        verbose_name=_("Answered By"),
    )
    status = models.CharField(
        max_length=20,
        choices=ClarificationStatus.choices,
        default=ClarificationStatus.PENDING,
        db_index=True,
        verbose_name=_("Status"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    answered_at = models.DateTimeField(null=True, blank=True, verbose_name=_("Answered At"))

    class Meta:
        ordering = ["status", "-created_at"]
        verbose_name = _("Product Clarification")
        verbose_name_plural = _("Product Clarifications")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._initial_status = self.status

    def __str__(self):
        return f"{self.get_category_display()} - {self.product.display_title}"

    def save(self, *args, **kwargs):
        self._previous_status = getattr(self, "_initial_status", None)
        super().save(*args, **kwargs)
        self._initial_status = self.status

    def resolve(self, answer: str, answered_by=None, commit=True):
        self.answer = answer
        self.answered_by = answered_by
        self.status = ClarificationStatus.RESOLVED
        self.answered_at = timezone.now()
        if commit:
            self.save(update_fields=["answer", "answered_by", "status", "answered_at"])


@receiver(post_save, sender=ProductClarification)
def sync_product_on_clarification_save(sender, instance, created=False, **kwargs):
    if kwargs.get("raw", False):
        return
    product = instance.product
    if product.is_sold or product.status == ProductStatus.SOLD:
        return
    has_external_links = product.has_active_external_links
    if instance.is_direct_note:
        if has_external_links:
            product.add_platform_sync_reasons(PlatformSyncReason.OTHER, user=instance.asked_by, commit=True)
        return
    if instance.status == ClarificationStatus.PENDING:
        if has_external_links:
            product.add_platform_sync_reasons(PlatformSyncReason.OTHER, user=instance.asked_by, commit=False)
        if product.status != ProductStatus.AWAITING_INFO:
            product.status = ProductStatus.AWAITING_INFO
            notes = f"Clarification opened: {instance.question[:60]}" if instance.question else ""
            update_fields = ["status"]
            if has_external_links:
                update_fields.extend(["needs_platform_sync", "platform_sync_reasons"])
            product.save(
                update_fields=update_fields,
                changed_by=instance.asked_by,
                trigger="clarification_opened",
                notes=notes,
            )
        elif has_external_links:
            product.save(
                update_fields=["needs_platform_sync", "platform_sync_reasons"],
                changed_by=instance.asked_by,
            )
        if created and getattr(settings, "PUSH_NOTIFICATIONS_LIVE_SIGNALS", False):
            try:
                from .permissions import ROLE_ASSISTANT
                from .services.push_service import send_push_to_group

                send_push_to_group(
                    group_name=ROLE_ASSISTANT,
                    title=str(_("❓ New Doubt on %(title)s") % {"title": product.display_title}),
                    body=(instance.question or "")[:140],
                    url=f"/products/{product.pk}/",
                    tag=f"clarification-product-{product.pk}",
                    organization=product.organization,
                )
            except Exception:
                pass
    elif instance.status == ClarificationStatus.RESOLVED:
        if has_external_links:
            product.add_platform_sync_reasons(PlatformSyncReason.OTHER, user=instance.answered_by, commit=False)
        has_pending = product.clarifications.filter(status=ClarificationStatus.PENDING).exists()
        if not has_pending and product.status == ProductStatus.AWAITING_INFO:
            product.status = product.compute_lifecycle_status()
            notes = f"Clarification resolved: {instance.question[:60]}" if instance.question else ""
            update_fields = ["status", "is_sold"]
            if has_external_links:
                update_fields.extend(["needs_platform_sync", "platform_sync_reasons"])
            product.save(
                update_fields=update_fields,
                changed_by=instance.answered_by,
                trigger="clarification_resolved",
                notes=notes,
            )
        elif has_external_links:
            product.save(
                update_fields=["needs_platform_sync", "platform_sync_reasons"],
                changed_by=instance.answered_by,
            )
        was_pending = getattr(instance, "_previous_status", None) == ClarificationStatus.PENDING
        if (created or was_pending) and getattr(settings, "PUSH_NOTIFICATIONS_LIVE_SIGNALS", False):
            try:
                from .permissions import ROLE_MANAGER
                from .services.push_service import send_push_to_group

                send_push_to_group(
                    group_name=ROLE_MANAGER,
                    title=str(_("✅ Doubt Answered: %(title)s") % {"title": product.display_title}),
                    body=(instance.answer or str(_("Assistant provided clarification details.")))[:140],
                    url=f"/products/{product.pk}/",
                    tag=f"clarification-resolved-{product.pk}",
                    organization=product.organization,
                )
            except Exception:
                pass


@receiver(post_save, sender=Product)
def notify_managers_on_product_lifecycle_save(sender, instance, created=False, **kwargs):
    if kwargs.get("raw", False):
        return

    # Sourcing session batch grouping for newly created draft uploads
    if created and instance.status == ProductStatus.DRAFT:
        try:
            from .services.intake_batch_service import (
                process_pending_intake_batches,
                record_product_intake,
            )

            record_product_intake(product=instance, assistant=instance.created_by)
            if getattr(settings, "PUSH_NOTIFICATIONS_LIVE_SIGNALS", False):
                process_pending_intake_batches()
        except Exception:
            pass
        return

    if not getattr(settings, "PUSH_NOTIFICATIONS_LIVE_SIGNALS", False):
        return

    previous_status = getattr(instance, "_previous_status", None)
    try:
        from .permissions import ROLE_MANAGER
        from .services.push_service import send_push_to_group

        if instance.status == ProductStatus.PRICE_PENDING and (
            created or previous_status != ProductStatus.PRICE_PENDING
        ):
            send_push_to_group(
                group_name=ROLE_MANAGER,
                title=str(_("🏷️ Price Needed: %(title)s") % {"title": instance.display_title}),
                body=str(_("Title and description are ready — waiting for sale price (€).")),
                url=f"/products/{instance.pk}/",
                tag=f"product-price-pending-{instance.pk}",
                organization=instance.organization,
            )

        # Out-of-sync notification when published product transitions needs_platform_sync: False -> True
        was_in_sync = not getattr(instance, "_previous_needs_platform_sync", False)
        if (
            instance.needs_platform_sync
            and was_in_sync
            and not getattr(instance, "is_deleted", False)
            and not instance.is_sold
            and instance.status != ProductStatus.SOLD
        ):
            from .services.push_service import send_out_of_sync_notification

            send_out_of_sync_notification(instance)
    except Exception:
        pass


@receiver(post_delete, sender=ProductClarification)
def sync_product_on_clarification_delete(sender, instance, **kwargs):
    if kwargs.get("raw", False):
        return
    if is_product_deleting(instance.product_id):
        return
    try:
        product = instance.product
    except Product.DoesNotExist:
        return
    if product.is_sold or product.status == ProductStatus.SOLD:
        return
    has_pending = product.clarifications.filter(status=ClarificationStatus.PENDING).exists()
    if not has_pending and product.status == ProductStatus.AWAITING_INFO:
        product.status = product.compute_lifecycle_status()
        notes = f"Clarification deleted: {instance.question[:60]}" if instance.question else ""
        product.save(
            update_fields=["status", "is_sold"],
            trigger="clarification_resolved",
            notes=notes,
        )


@receiver(post_save, sender=ProductListingLink)
def sync_product_on_listing_link_save(sender, instance, created=False, **kwargs):
    if kwargs.get("raw", False):
        return
    product = instance.product
    if product.is_sold or product.status in (ProductStatus.SOLD, ProductStatus.BLOCKED, ProductStatus.AWAITING_INFO):
        return
    site_name = instance.site.name if instance.site else "Marketplace"
    action = "added" if created else "updated"
    trigger = "marketplace_link_added" if instance.is_active else "marketplace_link_removed"
    notes = f"Marketplace link {action} ({site_name})"
    product.sync_lifecycle_status(trigger=trigger, notes=notes)


@receiver(post_delete, sender=ProductListingLink)
def sync_product_on_listing_link_delete(sender, instance, **kwargs):
    if kwargs.get("raw", False):
        return
    if is_product_deleting(instance.product_id):
        return
    try:
        product = instance.product
    except Product.DoesNotExist:
        return
    if product.is_sold or product.status in (ProductStatus.SOLD, ProductStatus.BLOCKED, ProductStatus.AWAITING_INFO):
        return
    site_name = instance.site.name if instance.site else "Marketplace"
    notes = f"Marketplace link deleted ({site_name})"
    product.sync_lifecycle_status(trigger="marketplace_link_removed", notes=notes)


@receiver(post_save, sender=ProductImage)
def sync_product_on_image_save(sender, instance, created=False, **kwargs):
    if kwargs.get("raw", False):
        return
    product = instance.product
    if product.is_sold or product.status in (ProductStatus.SOLD, ProductStatus.BLOCKED, ProductStatus.AWAITING_INFO):
        return
    product.sync_lifecycle_status(trigger="image_added" if created else "image_updated")


@receiver(post_delete, sender=ProductImage)
def cleanup_product_image_file_on_delete(sender, instance, **kwargs):
    """
    Guarantees physical media files (.webp) are deleted from default_storage
    (OCI Object Storage bucket or local media) whenever a ProductImage record is deleted.
    """
    if instance.image and instance.image.name:
        try:
            from django.core.files.storage import default_storage

            default_storage.delete(instance.image.name)
        except Exception:
            pass


@receiver(post_delete, sender=ProductImage)
def sync_product_on_image_delete(sender, instance, **kwargs):
    if kwargs.get("raw", False):
        return
    if is_product_deleting(instance.product_id):
        return
    try:
        product = instance.product
    except Product.DoesNotExist:
        return
    if product.is_sold or product.status in (ProductStatus.SOLD, ProductStatus.BLOCKED, ProductStatus.AWAITING_INFO):
        return
    product.sync_lifecycle_status(trigger="image_deleted")


class DatabaseBackupLog(models.Model):
    filename = models.CharField(
        max_length=255,
        verbose_name=_("Filename"),
        help_text=_("Name of generated backup archive (e.g. db_20261014_030000.sqlite3.gz)"),
    )
    remote_path = models.CharField(
        max_length=500,
        verbose_name=_("Remote Path"),
        help_text=_("Storage object path in OCI Object Storage bucket or local path"),
    )
    file_size = models.BigIntegerField(
        default=0,
        verbose_name=_("File Size (Bytes)"),
        help_text=_("Size of backup archive in bytes"),
    )
    duration_seconds = models.FloatField(
        default=0.0,
        verbose_name=_("Duration (Seconds)"),
        help_text=_("Total backup execution time in seconds"),
    )
    status = models.CharField(
        max_length=20,
        choices=BackupStatus.choices,
        default=BackupStatus.SUCCESS,
        db_index=True,
        verbose_name=_("Status"),
    )
    trigger_type = models.CharField(
        max_length=20,
        choices=BackupTriggerType.choices,
        default=BackupTriggerType.SCHEDULED,
        verbose_name=_("Trigger Type"),
    )
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="database_backups",
        verbose_name=_("Triggered By"),
        help_text=_("User who initiated manual backup (null for scheduled/CLI runs)"),
    )
    error_message = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Error Message"),
        help_text=_("Detailed exception trace or error description if backup failed"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Created At"),
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Database Backup Log")
        verbose_name_plural = _("Database Backup Logs")

    def __str__(self):
        created_str = self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else ""
        return f"{self.filename or _('Backup')} - {self.get_status_display()} ({created_str})"

    @property
    def file_size_display(self) -> str:
        """Return human-readable formatted file size."""
        size = self.file_size
        if size < 1024:
            return f"{size} B"
        elif size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        elif size < 1024 * 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        else:
            return f"{size / (1024 * 1024 * 1024):.2f} GB"


class PushSubscription(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="push_subscriptions",
        verbose_name=_("User"),
    )
    endpoint = models.URLField(
        max_length=1000,
        unique=True,
        validators=[HTTP_URL_VALIDATOR],
        verbose_name=_("Push Endpoint"),
        help_text=_("Unique browser push service endpoint URL"),
    )
    p256dh = models.CharField(
        max_length=255,
        verbose_name=_("P-256DH Key"),
        help_text=_("Client public encryption key (Base64URL)"),
    )
    auth = models.CharField(
        max_length=255,
        verbose_name=_("Auth Secret"),
        help_text=_("Client authentication secret (Base64URL)"),
    )
    user_agent = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name=_("User Agent"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = _("Push Subscription")
        verbose_name_plural = _("Push Subscriptions")

    def __str__(self):
        return f"{self.user.username} ({self.endpoint[:40]}...)"


class ProductStatusLog(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="status_logs",
        verbose_name=_("Organization"),
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="status_logs",
        verbose_name=_("Product"),
        help_text=_("The product whose state changed (null if permanently purged)"),
    )
    product_id_snapshot = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Archived Product ID"),
        help_text=_("Preserved ID of product when record is permanently purged"),
    )
    product_title_snapshot = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name=_("Archived Product Title"),
        help_text=_("Preserved title/display of product when record is permanently purged"),
    )
    from_status = models.CharField(
        max_length=20,
        choices=ProductStatus.choices,
        null=True,
        blank=True,
        verbose_name=_("From Status"),
        help_text=_("Previous lifecycle status (null for initial creation)"),
    )
    to_status = models.CharField(
        max_length=20,
        choices=ProductStatus.choices,
        null=True,
        blank=True,
        verbose_name=_("To Status"),
        help_text=_("New lifecycle status (null if permanently purged)"),
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="status_changes",
        verbose_name=_("Changed By"),
        help_text=_("User who initiated the change (null if automated system event)"),
    )
    trigger = models.CharField(
        max_length=50,
        blank=True,
        default="",
        verbose_name=_("Trigger / Reason"),
        help_text=_("Machine code for event trigger (e.g. intake, staging_update, clarification_opened, etc.)"),
    )
    notes = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Notes / Description"),
        help_text=_("Human-readable explanation or contextual details"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Timestamp"),
        help_text=_("Exact time the state change was recorded"),
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Product Status Log")
        verbose_name_plural = _("Product Status Logs")

    def save(self, *args, **kwargs):
        if self.product_id and not self.product_id_snapshot:
            self.product_id_snapshot = self.product_id
        if self.product and not self.product_title_snapshot:
            self.product_title_snapshot = getattr(self.product, "display_title", "")
        if not self.organization_id and self.product_id and self.product:
            self.organization_id = getattr(self.product, "organization_id", None)
        super().save(*args, **kwargs)

    def __str__(self):
        from_s = self.from_status or _("New")
        to_s = self.to_status or _("Purged")
        if self.product_id:
            prod_ref = f"{_('Product')} #{self.product_id}"
        elif self.product_id_snapshot:
            prod_ref = f"{_('Product')} #{self.product_id_snapshot} ({self.product_title_snapshot})"
        else:
            prod_ref = str(_("Purged Item"))
        return f"{prod_ref}: {from_s} -> {to_s} ({self.created_at:%Y-%m-%d %H:%M})"


def log_status_change(product, from_status, to_status, user=None, trigger="", notes=""):
    """
    Creates an immutable audit log entry for a product lifecycle status change.
    Ignores no-op transitions where from_status == to_status on existing products.
    """
    if product and product.pk and from_status == to_status and not trigger:
        return None
    acting_user = user if (user and getattr(user, "is_authenticated", False)) else None
    prod_id = product.pk if product else None
    prod_title = getattr(product, "display_title", "") if product else ""
    org_id = getattr(product, "organization_id", None) if product else None
    return ProductStatusLog.objects.create(
        organization_id=org_id,
        product=product,
        product_id_snapshot=prod_id,
        product_title_snapshot=prod_title,
        from_status=from_status,
        to_status=to_status,
        changed_by=acting_user,
        trigger=trigger or "",
        notes=notes or "",
    )


class IntakeBatchSession(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="intake_batches",
        default=get_default_organization_id,
        verbose_name=_("Organization"),
    )
    assistant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="intake_batches",
        verbose_name=_("Assistant"),
        help_text=_("The assistant who uploaded products during this session"),
    )
    started_at = models.DateTimeField(
        default=timezone.now,
        verbose_name=_("Started At"),
        help_text=_("Timestamp when the first product of the batch was uploaded"),
    )
    last_activity_at = models.DateTimeField(
        default=timezone.now,
        db_index=True,
        verbose_name=_("Last Activity At"),
        help_text=_("Timestamp of the most recent product upload in this session"),
    )
    product_count = models.PositiveIntegerField(
        default=1,
        verbose_name=_("Product Count"),
        help_text=_("Total number of products cataloged during this batch session"),
    )
    is_notified = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Is Notified"),
        help_text=_("Whether the consolidated manager push notification has been sent"),
    )
    closed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Closed At"),
        help_text=_("Timestamp when the session was finalized and marked closed"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_activity_at"]
        verbose_name = _("Intake Batch Session")
        verbose_name_plural = _("Intake Batch Sessions")
        indexes = [
            models.Index(fields=["is_notified", "last_activity_at"]),
            models.Index(fields=["organization", "is_notified", "last_activity_at"]),
            models.Index(fields=["assistant", "is_notified"]),
        ]

    def __str__(self):
        assistant_name = self.assistant.get_full_name() or self.assistant.username
        status_label = _("Notified") if self.is_notified else _("Pending")
        return f"Batch #{self.pk} by {assistant_name} ({self.product_count} items) - {status_label}"


class PromptAbuseLog(models.Model):
    organization = models.ForeignKey(
        Organization,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="prompt_abuse_logs",
        verbose_name=_("Organization"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="prompt_abuse_logs",
        verbose_name=_("User"),
    )
    endpoint = models.CharField(
        max_length=60,
        db_index=True,
        verbose_name=_("Endpoint"),
        help_text=_("AI endpoint where the suspicious input was submitted"),
    )
    matched_rules = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Matched Firewall Rules"),
    )
    excerpt = models.CharField(
        max_length=300,
        blank=True,
        default="",
        verbose_name=_("Input Excerpt"),
    )
    was_blocked = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Was Blocked"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Created At"),
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Prompt Abuse Log")
        verbose_name_plural = _("Prompt Abuse Logs")

    def __str__(self):
        rules_str = ", ".join(self.matched_rules or []) or "heuristic"
        return f"[{self.endpoint}] {rules_str} ({self.created_at:%Y-%m-%d %H:%M})"


class SubscriptionStatus(models.TextChoices):
    PENDING_CHECKOUT = "pending_checkout", _("Pending Checkout")
    TRIALING = "trialing", _("Trialing")
    ACTIVE = "active", _("Active")
    PAST_DUE = "past_due", _("Past Due")
    CANCELED = "canceled", _("Canceled")
    PAUSED = "paused", _("Paused")


class BillingProvider(models.TextChoices):
    MANUAL = "manual", _("Manual / Admin")
    STRIPE = "stripe", _("Stripe")


CANONICAL_FEATURE_FLAGS: tuple[str, ...] = (
    "ai_pricing",
    "ai_web_search",
    "ai_policy_analyzer",
    "initial_policy_check",
    "product_audit_log",
    "inventory_pallets",
    "marketplace_sync",
    "team_assistants",
    "push_notifications",
    "public_storefront",
)

DEFAULT_CREDIT_WEIGHTS: dict[str, int] = {
    "intake_identify": 1,
    "copywriting": 1,
    "verify_compliance": 1,
    "web_search_research": 3,
}


class Plan(models.Model):
    code = models.SlugField(
        max_length=50,
        unique=True,
        verbose_name=_("Plan Code"),
    )
    name = models.CharField(
        max_length=100,
        verbose_name=_("Plan Name"),
    )
    name_es = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name=_("Plan Name (Spanish)"),
    )
    description = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Description"),
    )
    description_es = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Description (Spanish)"),
    )
    monthly_price_eur = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name=_("Monthly Price (€)"),
    )
    stripe_price_id = models.CharField(
        max_length=120,
        blank=True,
        default="",
        verbose_name=_("Stripe Price ID"),
    )
    trial_period_days = models.PositiveSmallIntegerField(
        default=0,
        verbose_name=_("Trial Period (Days)"),
        help_text=_("Free trial duration in days when subscribing via Stripe (0 = direct pay, no trial)."),
    )
    trial_ai_credits = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Trial AI Credits"),
        help_text=_(
            "Capped non-recharging AI credits granted during a free trial. "
            "Leave blank to inherit monthly AI credits."
        ),
    )
    stripe_coupon_id = models.CharField(
        max_length=120,
        blank=True,
        default="",
        verbose_name=_("Stripe Offer Coupon ID"),
        help_text=_("Optional Stripe Coupon ID automatically applied to new Checkout sessions for this plan."),
    )
    promo_badge_en = models.CharField(
        max_length=60,
        blank=True,
        default="",
        verbose_name=_("Offer Badge (EN)"),
    )
    promo_badge_es = models.CharField(
        max_length=60,
        blank=True,
        default="",
        verbose_name=_("Offer Badge (ES)"),
    )
    max_active_products = models.PositiveIntegerField(
        default=50,
        verbose_name=_("Max Active Products"),
        help_text=_("Base cap on non-deleted, non-sold products (0 when unlimited)"),
    )
    monthly_ai_credits = models.PositiveIntegerField(
        default=100,
        verbose_name=_("Monthly AI Credits"),
    )
    max_photos_per_product = models.PositiveIntegerField(
        default=10,
        verbose_name=_("Max Photos per Product"),
    )
    max_ai_photos_per_product = models.PositiveIntegerField(
        default=3,
        verbose_name=_("Max AI Photos per Product"),
    )
    max_seats = models.PositiveIntegerField(
        default=1,
        verbose_name=_("Max Team Seats"),
    )
    feature_flags = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Feature Flags"),
    )
    credit_weights = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("AI Credit Weights"),
    )
    display_order = models.PositiveSmallIntegerField(
        default=10,
        db_index=True,
        verbose_name=_("Display Order"),
    )
    is_default = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Is Default Plan"),
    )
    is_unlimited = models.BooleanField(
        default=False,
        verbose_name=_("Is Unlimited"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
    )
    is_public = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Show on Public Landing"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["display_order", "monthly_price_eur", "id"]
        verbose_name = _("Plan")
        verbose_name_plural = _("Plans")

    def __str__(self):
        return f"{self.name} ({self.code})"

    def get_localized_name(self, lang: str | None = None) -> str:
        active_lang = (lang or get_language() or "en").lower()
        if active_lang.startswith("es") and (self.name_es or "").strip():
            return self.name_es.strip()
        return self.name

    def get_localized_description(self, lang: str | None = None) -> str:
        active_lang = (lang or get_language() or "en").lower()
        if active_lang.startswith("es") and (self.description_es or "").strip():
            return self.description_es.strip()
        return self.description

    @property
    def effective_trial_ai_credits(self) -> int:
        """Returns the non-recharging AI credit cap granted during a free trial."""
        if self.trial_ai_credits is not None:
            return int(self.trial_ai_credits)
        return int(self.monthly_ai_credits)

    def get_localized_promo_badge(self, lang: str | None = None) -> str:
        active_lang = (lang or get_language() or "en").lower()
        if active_lang.startswith("es") and (self.promo_badge_es or "").strip():
            return self.promo_badge_es.strip()
        return (self.promo_badge_en or "").strip()


class Subscription(models.Model):
    organization = models.OneToOneField(
        Organization,
        on_delete=models.CASCADE,
        related_name="subscription",
        verbose_name=_("Organization"),
    )
    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        related_name="subscriptions",
        verbose_name=_("Plan"),
    )
    status = models.CharField(
        max_length=20,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.TRIALING,
        db_index=True,
        verbose_name=_("Status"),
    )
    billing_provider = models.CharField(
        max_length=20,
        choices=BillingProvider.choices,
        default=BillingProvider.MANUAL,
        verbose_name=_("Billing Provider"),
    )
    stripe_customer_id = models.CharField(
        max_length=120,
        null=True,
        blank=True,
        db_index=True,
        verbose_name=_("Stripe Customer ID"),
    )
    stripe_subscription_id = models.CharField(
        max_length=120,
        null=True,
        blank=True,
        unique=True,
        verbose_name=_("Stripe Subscription ID"),
    )
    stripe_price_id = models.CharField(
        max_length=120,
        null=True,
        blank=True,
        verbose_name=_("Stripe Price ID Snapshot"),
    )
    current_period_start = models.DateTimeField(
        default=timezone.now,
        verbose_name=_("Current Period Start"),
    )
    current_period_end = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Current Period End"),
    )
    trial_end = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Trial End"),
    )
    cancel_at_period_end = models.BooleanField(
        default=False,
        verbose_name=_("Cancel at Period End"),
    )
    has_used_trial = models.BooleanField(
        default=False,
        verbose_name=_("Has Used Trial"),
    )
    last_paid_invoice_id = models.CharField(
        max_length=120,
        blank=True,
        default="",
        verbose_name=_("Last Paid Invoice ID"),
    )
    ai_credits_balance = models.IntegerField(
        default=100,
        verbose_name=_("AI Credits Balance"),
    )
    ai_credits_used_period = models.PositiveIntegerField(
        default=0,
        verbose_name=_("AI Credits Used in Period"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["organization_id"]
        verbose_name = _("Subscription")
        verbose_name_plural = _("Subscriptions")

    def __str__(self):
        return f"{self.organization} — {self.plan.code} ({self.status})"


class OrganizationFeatureOverride(models.Model):
    organization = models.OneToOneField(
        Organization,
        on_delete=models.CASCADE,
        related_name="feature_override",
        verbose_name=_("Organization"),
    )
    feature_flags_override = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Feature Flag Overrides"),
    )
    max_active_products_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Max Active Products Override"),
    )
    monthly_ai_credits_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Monthly AI Credits Override"),
    )
    max_photos_per_product_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Max Photos per Product Override"),
    )
    max_ai_photos_per_product_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Max AI Photos per Product Override"),
    )
    max_seats_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Max Seats Override"),
    )
    credit_weights_override = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("AI Credit Weight Overrides"),
    )
    notes = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Internal Notes"),
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_org_overrides",
        verbose_name=_("Updated By"),
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        verbose_name = _("Organization Feature Override")
        verbose_name_plural = _("Organization Feature Overrides")

    def __str__(self):
        return f"Overrides for {self.organization}"


class AICreditLedger(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="credit_ledger",
        verbose_name=_("Organization"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ai_credit_events",
        verbose_name=_("User"),
    )
    product = models.ForeignKey(
        Product,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ai_credit_events",
        verbose_name=_("Product"),
    )
    action_key = models.CharField(
        max_length=40,
        db_index=True,
        verbose_name=_("Action Key"),
    )
    delta = models.IntegerField(verbose_name=_("Credit Delta"))
    balance_after = models.IntegerField(verbose_name=_("Balance After"))
    metadata = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Metadata"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Created At"),
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("AI Credit Ledger Entry")
        verbose_name_plural = _("AI Credit Ledger")

    def __str__(self):
        sign = "+" if self.delta > 0 else ""
        return f"{self.organization} [{self.action_key}] {sign}{self.delta} -> {self.balance_after}"


class FeatureDemandEvent(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="demand_events",
        verbose_name=_("Organization"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="feature_demand_events",
        verbose_name=_("User"),
    )
    feature_key = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name=_("Feature Key"),
    )
    source_view = models.CharField(
        max_length=80,
        blank=True,
        default="",
        verbose_name=_("Source View"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Created At"),
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("Feature Demand Event")
        verbose_name_plural = _("Feature Demand Events")

    def __str__(self):
        return f"{self.organization} clicked {self.feature_key} ({self.source_view or 'app'})"


def validate_optional_phone(value: str) -> None:
    """Validate optional subscriber phone numbers (7-15 digits, +, spaces, hyphens, parentheses)."""
    cleaned = (value or "").strip()
    if not cleaned:
        return
    if len(cleaned) > 32 or not re.fullmatch(r"\+?[0-9\s().-]+", cleaned):
        raise ValidationError(
            _("Enter a valid phone number (7-15 digits, optional + prefix).")
        )
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 15:
        raise ValidationError(
            _("Phone number must contain between 7 and 15 digits.")
        )


def normalize_optional_phone(value: str | None) -> str:
    """Collapse internal whitespace around an optional phone input string."""
    return " ".join((value or "").split())[:32]


class UserProfile(models.Model):
    """Per-user SaaS profile extending auth.User with optional phone and verified email-change state."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name=_("User"),
    )
    phone = models.CharField(
        max_length=32,
        blank=True,
        default="",
        validators=[validate_optional_phone],
        verbose_name=_("Phone Number"),
    )
    pending_email = models.EmailField(
        blank=True,
        default="",
        verbose_name=_("Pending Email Address"),
    )
    pending_email_requested_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Pending Email Requested At"),
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        verbose_name = _("User Profile")
        verbose_name_plural = _("User Profiles")

    def __str__(self):
        return f"Profile<{self.user_id}>"


def get_or_create_user_profile(user) -> UserProfile:
    """Safely fetch or lazily create the UserProfile row for an authenticated User."""
    profile, _created = UserProfile.objects.get_or_create(user=user)
    return profile


META_PIXEL_CONFIG_CACHE_KEY = "saas:meta_pixel_config:v1"
META_PIXEL_ID_VALIDATOR = RegexValidator(
    regex=r"^[0-9]{5,25}$",
    message=_("Enter a valid numeric Meta Pixel Tag ID (5 to 25 digits)."),
)
GTM_CONTAINER_ID_VALIDATOR = RegexValidator(
    regex=r"^GTM-[A-Z0-9]{4,20}$",
    message=_("Enter a valid Google Tag Manager Container ID (e.g. GTM-XXXXXXX)."),
)


class PlatformAnalyticsSettings(models.Model):
    """Singleton platform-level SaaS analytics configuration overriding .env defaults."""

    singleton_key = models.CharField(
        max_length=20,
        unique=True,
        default="default",
        editable=False,
        verbose_name=_("Singleton Key"),
    )
    meta_pixel_enabled_override = models.BooleanField(
        null=True,
        blank=True,
        default=None,
        verbose_name=_("Meta Pixel Enabled Override"),
        help_text=_("Leave unset (Unknown) to inherit the .env META_PIXEL_ENABLED setting."),
    )
    meta_pixel_id = models.CharField(
        max_length=25,
        blank=True,
        default="",
        validators=[META_PIXEL_ID_VALIDATOR],
        verbose_name=_("Meta Pixel Tag ID"),
        help_text=_("Numeric Meta Pixel Tag ID (5–25 digits). Leave blank to inherit the .env META_PIXEL_ID setting."),
    )
    gtm_enabled_override = models.BooleanField(
        null=True,
        blank=True,
        default=None,
        verbose_name=_("Google Tag Manager (GTM) Enabled Override"),
        help_text=_("Leave unset (Unknown) to inherit the .env SAAS_GTM_ENABLED setting."),
    )
    gtm_container_id = models.CharField(
        max_length=32,
        blank=True,
        default="",
        validators=[GTM_CONTAINER_ID_VALIDATOR],
        verbose_name=_("Google Tag Manager (GTM) Container ID"),
        help_text=_(
            "GTM Container ID (e.g. GTM-XXXXXXX). Leave blank to inherit the .env SAAS_GTM_CONTAINER_ID setting."
        ),
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="analytics_settings_updates",
        verbose_name=_("Updated By"),
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        verbose_name = _("Platform Analytics Settings")
        verbose_name_plural = _("Platform Analytics Settings")

    def __str__(self):
        return (
            f"PlatformAnalyticsSettings("
            f"pixel={self.meta_pixel_id or 'env-fallback'}, "
            f"gtm={self.gtm_container_id or 'env-fallback'})"
        )

    def _normalize_tracking_ids(self):
        self.meta_pixel_id = (self.meta_pixel_id or "").strip()
        self.gtm_container_id = (self.gtm_container_id or "").strip().upper()

    def clean_fields(self, exclude=None):
        self._normalize_tracking_ids()
        super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        self._normalize_tracking_ids()

    def save(self, *args, **kwargs):
        self._normalize_tracking_ids()
        super().save(*args, **kwargs)
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)

    def delete(self, *args, **kwargs):
        result = super().delete(*args, **kwargs)
        cache.delete(META_PIXEL_CONFIG_CACHE_KEY)
        return result

    @classmethod
    def get_solo(cls) -> "PlatformAnalyticsSettings":
        """Fetch or create the singleton PlatformAnalyticsSettings record."""
        settings_obj, _created = cls.objects.get_or_create(singleton_key="default")
        return settings_obj


class FeedbackCategory(models.TextChoices):
    BUG = "bug", _("Bug / Error")
    FRICTION = "friction", _("Workflow Friction")
    IDEA = "idea", _("Idea / Suggestion")


class FeedbackStatus(models.TextChoices):
    OPEN = "open", _("Open")
    RESOLVED = "resolved", _("Resolved")


class SubscriberFeedback(models.Model):
    """SaaS subscriber bug, friction, or feature feedback with silent diagnostic context."""

    organization = models.ForeignKey(
        Organization,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="feedback_entries",
        verbose_name=_("Organization"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="feedback_entries",
        verbose_name=_("User"),
    )
    category = models.CharField(
        max_length=20,
        choices=FeedbackCategory.choices,
        default=FeedbackCategory.BUG,
        db_index=True,
        verbose_name=_("Category"),
    )
    message = models.TextField(
        max_length=2000,
        verbose_name=_("Message"),
    )
    status = models.CharField(
        max_length=20,
        choices=FeedbackStatus.choices,
        default=FeedbackStatus.OPEN,
        db_index=True,
        verbose_name=_("Status"),
    )
    page_url = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name=_("Page URL"),
    )
    plan_code = models.CharField(
        max_length=60,
        blank=True,
        default="",
        verbose_name=_("Plan Code"),
    )
    user_role = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name=_("User Role"),
    )
    viewport = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name=_("Viewport"),
    )
    user_agent = models.CharField(
        max_length=300,
        blank=True,
        default="",
        verbose_name=_("User Agent"),
    )
    build_commit = models.CharField(
        max_length=40,
        blank=True,
        default="",
        verbose_name=_("Build Commit"),
    )
    submitter_email = models.EmailField(
        blank=True,
        default="",
        verbose_name=_("Submitter Email"),
    )
    submitter_phone = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name=_("Submitter Phone"),
    )
    email_sent = models.BooleanField(
        default=False,
        verbose_name=_("Alert Email Sent"),
    )
    admin_notes = models.TextField(
        blank=True,
        default="",
        max_length=2000,
        verbose_name=_("Admin Notes"),
    )
    resolved_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Resolved At"),
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="resolved_feedback_entries",
        verbose_name=_("Resolved By"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Created At"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("Updated At"),
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Subscriber Feedback")
        verbose_name_plural = _("Subscriber Feedback")
        indexes = [
            models.Index(fields=["status", "-created_at"], name="idx_sub_feedback_status_dt"),
            models.Index(fields=["organization", "-created_at"], name="idx_sub_feedback_org_dt"),
        ]

    def __str__(self):
        return f"[{self.category}] #{self.pk} ({self.status})"


class StripeWebhookStatus(models.TextChoices):
    RECEIVED = "received", _("Received")
    PROCESSED = "processed", _("Processed")
    IGNORED = "ignored", _("Ignored")
    FAILED = "failed", _("Failed")


class TrialRedemption(models.Model):
    """Permanent anti-abuse ledger tracking canonical normalized email hashes that used a free trial."""

    email_hash = models.CharField(
        max_length=64,
        unique=True,
        db_index=True,
        verbose_name=_("Normalized Email Hash"),
    )
    organization = models.ForeignKey(
        Organization,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="trial_redemptions",
        verbose_name=_("Organization"),
    )
    plan_code = models.CharField(
        max_length=50,
        blank=True,
        default="",
        verbose_name=_("Plan Code"),
    )
    stripe_customer_id = models.CharField(
        max_length=120,
        blank=True,
        default="",
        verbose_name=_("Stripe Customer ID"),
    )
    stripe_subscription_id = models.CharField(
        max_length=120,
        blank=True,
        default="",
        verbose_name=_("Stripe Subscription ID"),
    )
    redeemed_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Redeemed At"),
    )

    class Meta:
        ordering = ["-redeemed_at"]
        verbose_name = _("Trial Redemption")
        verbose_name_plural = _("Trial Redemptions")

    def __str__(self):
        return f"{self.plan_code or 'trial'} ({self.email_hash[:12]}...)"


class StripeWebhookEvent(models.Model):
    """Idempotent Stripe webhook log and Platform Admin diagnostic inspector entry."""

    event_id = models.CharField(
        max_length=120,
        unique=True,
        db_index=True,
        verbose_name=_("Stripe Event ID"),
    )
    event_type = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name=_("Event Type"),
    )
    livemode = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_("Live Mode"),
    )
    status = models.CharField(
        max_length=20,
        choices=StripeWebhookStatus.choices,
        default=StripeWebhookStatus.RECEIVED,
        db_index=True,
        verbose_name=_("Processing Status"),
    )
    organization = models.ForeignKey(
        Organization,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stripe_webhook_events",
        verbose_name=_("Organization"),
    )
    payload_summary = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Sanitized Payload Summary"),
    )
    error_message = models.TextField(
        blank=True,
        default="",
        max_length=2000,
        verbose_name=_("Error Message"),
    )
    received_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("Received At"),
    )
    processed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Processed At"),
    )

    class Meta:
        ordering = ["-received_at"]
        verbose_name = _("Stripe Webhook Event")
        verbose_name_plural = _("Stripe Webhook Events")
        indexes = [
            models.Index(fields=["status", "-received_at"], name="idx_stripe_evt_status_dt"),
        ]

    def __str__(self):
        return f"{self.event_type} ({self.event_id}) [{self.status}]"
