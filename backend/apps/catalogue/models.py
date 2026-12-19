"""Catalogue resource records with a stable server-generated identifier.

Catalogue fields will be customised later; e-books remain the current focus.
Implements FR-CAT-001, FR-CAT-002, FR-CAT-003 and UC-01 (ILMDAS-37).
"""

from __future__ import annotations

import datetime as dt
import re
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

_DATE_YEAR = re.compile(r"^\d{4}$")
_DATE_MONTH = re.compile(r"^\d{4}-\d{2}$")
_DATE_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_publication_date(value: str) -> None:
    """Accept a year, a year and month, or a full ISO calendar date."""
    if not value:
        return
    if _DATE_YEAR.fullmatch(value):
        return
    if _DATE_MONTH.fullmatch(value):
        _, month = (int(part) for part in value.split("-"))
        if not 1 <= month <= 12:
            raise ValidationError("Enter a valid year and month (YYYY-MM).")
        return
    if _DATE_DAY.fullmatch(value):
        try:
            dt.date.fromisoformat(value)
        except ValueError as error:
            raise ValidationError("Enter a valid calendar date (YYYY-MM-DD).") from error
        return
    raise ValidationError(
        "Enter a year (YYYY), year and month (YYYY-MM), or full date (YYYY-MM-DD)."
    )


class ResourceType(models.Model):
    """An administrator-managed catalogue resource type.

    ``code`` is immutable once created. Types are retired (``active=False``), never
    deleted, so existing catalogue records keep a valid reference.
    """

    ACCESS_CHOICES = (
        ("public", "Public"),
        ("member", "Members only"),
        ("staff", "Staff only"),
        ("restricted", "Restricted"),
    )

    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    is_physical = models.BooleanField(default=False)
    is_digital = models.BooleanField(default=True)
    allowed_formats = models.JSONField(default=list, blank=True)
    default_access_level = models.CharField(max_length=16, choices=ACCESS_CHOICES, default="public")
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return f"{self.code} ({self.name})"

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            previous = ResourceType.objects.filter(pk=self.pk).first()
            if previous is not None and previous.code != self.code:
                raise ValidationError("A resource type code cannot be changed.")
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        formats = self.allowed_formats
        if not isinstance(formats, list) or not all(isinstance(item, str) for item in formats):
            raise ValidationError({"allowed_formats": "Enter a list of format codes."})
        if not (self.is_physical or self.is_digital):
            raise ValidationError(
                {"is_physical": "A resource type must be physical, digital, or both."}
            )


class ResourceCategory(models.Model):
    """A configurable subject/category with an optional DDC reference and parent."""

    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    ddc_reference = models.CharField(max_length=32, blank=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return f"{self.code} ({self.name})"

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            previous = ResourceCategory.objects.filter(pk=self.pk).first()
            if previous is not None and previous.code != self.code:
                raise ValidationError("A category code cannot be changed.")
        if self.parent_id and self.parent_id == self.pk:
            raise ValidationError({"parent": "A category cannot be its own parent."})
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        parent = self.parent
        seen = set()
        while parent is not None:
            if self.pk and parent.pk == self.pk:
                raise ValidationError({"parent": "A category cannot be under itself."})
            if parent.pk in seen:
                break
            seen.add(parent.pk)
            parent = parent.parent


class AuthorityRecord(models.Model):
    """An authority record for a person, organisation or uniform title.

    Creators may reference one where the library's authority file already has an
    entry. Records are referenced, never duplicated by name alone.
    """

    identifier = models.CharField(max_length=64, unique=True, blank=True)
    name = models.CharField(max_length=255)
    sort_name = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.identifier:
            self.identifier = f"AUTH-{uuid.uuid4().hex[:16].upper()}"
        super().save(*args, **kwargs)


class Resource(models.Model):
    """One catalogue resource (ILMDAS-37).

    ``identifier`` is assigned by the server on creation and never changes. The
    system primary key stays the internal ``id``, so a client can never choose the
    stable identifier.
    """

    class ResourceType(models.TextChoices):
        EBOOK = "ebook", "E-book"
        BOOK = "book", "Book"
        AUDIOBOOK = "audiobook", "Audiobook"
        JOURNAL = "journal", "Journal"
        ARTICLE = "article", "Article"
        THESIS = "thesis", "Thesis"
        REPORT = "report", "Report"
        MANUSCRIPT = "manuscript", "Manuscript"
        MAP = "map", "Map"
        VIDEO = "video", "Video"
        AUDIO = "audio", "Audio"
        DIGITAL_OBJECT = "digital_object", "Digital object"
        OTHER = "other", "Other"

    class AccessLevel(models.TextChoices):
        PUBLIC = "public", "Public"
        MEMBER = "member", "Members only"
        STAFF = "staff", "Staff only"
        RESTRICTED = "restricted", "Restricted"

    class Language(models.TextChoices):
        OROMOO = "om", "Afaan Oromoo"
        ENGLISH = "en", "English"
        AMHARIC = "am", "Amharic"
        # ISO 639-2/B codes are the canonical e-book metadata values; the legacy
        # two-letter codes stay accepted so existing records remain valid.
        OROMOO_ISO = "orm", "Afaan Oromoo"
        ENGLISH_ISO = "eng", "English"
        AMHARIC_ISO = "amh", "Amharic"

    class Carrier(models.TextChoices):
        TEXT = "text", "Text"
        COMPUTER = "computer", "Computer"
        ONLINE_RESOURCE = "online_resource", "Online resource"

    class AcquisitionModel(models.TextChoices):
        PURCHASED = "purchased", "Purchased"
        SUBSCRIPTION = "subscription", "Subscription"
        OPEN_ACCESS = "open_access", "Open access"
        DDA = "dda", "Demand-driven acquisition (DDA)"

    class AccessScope(models.TextChoices):
        PUBLIC = "public", "Public"
        REGISTERED_MEMBERS = "registered_members", "Registered members"
        ON_CAMPUS_ONLY = "on_campus_only", "On-campus only"
        STAFF_ONLY = "staff_only", "Staff only"

    class FileFormat(models.TextChoices):
        EPUB = "epub", "EPUB"
        PDF = "pdf", "PDF"
        PDF_A = "pdf_a", "PDF/A"
        OTHER = "other", "Other"

    class WcagLevel(models.TextChoices):
        A = "A", "Level A"
        AA = "AA", "Level AA"
        AAA = "AAA", "Level AAA"

    class Ownership(models.TextChoices):
        LIBRARY = "library", "Library owned"
        LICENSED_DIGITAL = "licensed_digital", "Licensed digital"
        EXTERNAL = "external", "External"

    class Category(models.TextChoices):
        COMPUTER_SCIENCE = "computer_science", "Computer science"
        HISTORY = "history", "History"
        LITERATURE = "literature", "Literature"
        SCIENCE = "science", "Science"
        SOCIAL_SCIENCES = "social_sciences", "Social sciences"
        REFERENCE = "reference", "Reference"
        OTHER = "other", "Other"

    class ResourceStatus(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_REVIEW = "pending_review", "Pending review"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    class IndexStatus(models.TextChoices):
        """The last search-index attempt for an approved (published) resource."""

        NOT_INDEXED = "not_indexed", "Not indexed"
        INDEXED = "indexed", "Indexed"
        FAILED = "failed", "Indexing failed"

    identifier = models.CharField(
        max_length=40,
        unique=True,
        db_index=True,
        editable=False,
        help_text="Server-generated, stable resource identifier.",
    )
    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        help_text="Public opaque identifier.",
    )
    title = models.CharField(max_length=255)
    creator = models.CharField(max_length=255, blank=True)
    resource_type = models.CharField(max_length=64, choices=ResourceType.choices)
    resource_type_ref = models.ForeignKey(
        "ResourceType",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="resources",
    )
    categories = models.ManyToManyField(ResourceCategory, blank=True, related_name="resources")
    publication_date = models.CharField(
        max_length=10,
        blank=True,
        default="",
        validators=[validate_publication_date],
        help_text="A year (YYYY), year and month (YYYY-MM), or full date (YYYY-MM-DD).",
    )
    original_calendar_label = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="The original calendar label, e.g. Ethiopian calendar date.",
    )
    language = models.CharField(max_length=8, choices=Language.choices, blank=True, default="")
    ownership = models.CharField(
        max_length=16,
        choices=Ownership.choices,
        blank=True,
        default=Ownership.LIBRARY,
    )
    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        blank=True,
        default=Category.OTHER,
    )
    access_level = models.CharField(
        max_length=16,
        choices=AccessLevel.choices,
        default=AccessLevel.PUBLIC,
        db_index=True,
    )
    status = models.CharField(
        max_length=16,
        choices=ResourceStatus.choices,
        default=ResourceStatus.DRAFT,
        db_index=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)

    # Shown on the public record page (ILMDAS-55).
    description = models.TextField(blank=True, max_length=2000)
    # The cover image lives in private object storage; only its key is kept here. The
    # record's files are digital objects (apps.archive), zero or more per record.
    cover_object_key = models.CharField(max_length=255, blank=True, editable=False)
    cover_mime = models.CharField(max_length=32, blank=True, editable=False)

    # ---- E-book / digital first-version metadata (required at registration) ----
    subtitle = models.CharField(max_length=255, blank=True, default="")
    carrier = models.CharField(max_length=32, choices=Carrier.choices, blank=True, default="")
    publisher = models.CharField(max_length=255, blank=True, default="")
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    acquisition_model = models.CharField(
        max_length=20, choices=AcquisitionModel.choices, blank=True, default=""
    )
    access_scope = models.CharField(
        max_length=24, choices=AccessScope.choices, blank=True, default=""
    )
    vendor_url = models.URLField(max_length=500, blank=True, default="")
    file_format = models.CharField(
        max_length=32, choices=FileFormat.choices, blank=True, default=""
    )

    # ---- Recommended/optional metadata, added when known ----
    place_of_publication = models.CharField(max_length=255, blank=True, default="")
    series_name = models.CharField(max_length=255, blank=True, default="")
    series_volume = models.CharField(max_length=64, blank=True, default="")
    e_isbn = models.CharField(max_length=32, blank=True, default="")
    doi = models.CharField(max_length=255, blank=True, default="")
    oclc_number = models.CharField(max_length=64, blank=True, default="")
    edition_statement = models.CharField(max_length=255, blank=True, default="")
    lcsh_headings = models.JSONField(default=list, blank=True)
    mesh_headings = models.JSONField(default=list, blank=True)
    # Free-text discovery tags are deliberately separate from controlled LCSH/MeSH.
    tags = models.JSONField(default=list, blank=True)
    target_audience = models.CharField(max_length=255, blank=True, default="")
    reading_level = models.CharField(max_length=128, blank=True, default="")
    ddc_classification = models.CharField(max_length=64, blank=True, default="")
    lc_call_number = models.CharField(max_length=64, blank=True, default="")
    summary = models.TextField(blank=True, default="")
    table_of_contents = models.TextField(blank=True, default="")
    related_print_record = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="related_ebooks",
        help_text="The print record when the library owns a physical copy.",
    )
    license_statement = models.TextField(blank=True, default="")
    creative_commons_uri = models.URLField(max_length=500, blank=True, default="")
    vendor_contract_id = models.CharField(max_length=128, blank=True, default="")
    concurrent_user_limit = models.PositiveIntegerField(null=True, blank=True)
    loan_period_days = models.PositiveIntegerField(null=True, blank=True)
    drm_enabled = models.BooleanField(null=True, blank=True)
    offline_download_allowed = models.BooleanField(null=True, blank=True)
    printing_allowed = models.BooleanField(null=True, blank=True)
    copy_quota = models.PositiveIntegerField(null=True, blank=True)
    embargo_start_date = models.DateField(null=True, blank=True)
    subscription_expiry_date = models.DateField(null=True, blank=True)
    screen_reader_ready = models.BooleanField(null=True, blank=True)
    has_alt_text = models.BooleanField(null=True, blank=True)
    tagged_pdf = models.BooleanField(null=True, blank=True)
    wcag_level = models.CharField(max_length=8, choices=WcagLevel.choices, blank=True, default="")
    cover_image_reference = models.CharField(max_length=500, blank=True, default="")

    # ---- Internal acquisition and control metadata (staff only, never public) ----
    accession_number = models.CharField(max_length=128, blank=True, default="", db_index=True)
    collection = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Collection or owning department, e.g. Oromia Studies collection.",
    )
    acquisition_source = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Vendor, donor, exchange partner or other source of the item.",
    )
    acquisition_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Cost paid in the library's reporting currency, when applicable.",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # The account responsible for the latest material change. ``created_by`` keeps
    # the creator when a later editor or approver takes over.
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Search indexing is derived state: PostgreSQL stays the authority. These fields
    # record the last attempt so staff can see when indexing failed (FR-CAT-009).
    index_status = models.CharField(
        max_length=16,
        choices=IndexStatus.choices,
        default=IndexStatus.NOT_INDEXED,
        db_index=True,
    )
    index_error = models.TextField(blank=True)
    indexed_at = models.DateTimeField(null=True, blank=True)
    last_index_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "resource_type", "access_level"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(access_level__in=["public", "member", "staff", "restricted"]),
                name="catalogue_resource_access_level_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.identifier} ({self.title})"

    @property
    def is_approved(self) -> bool:
        """Approved records are the ones published to the catalogue index."""
        return self.status == self.ResourceStatus.PUBLISHED

    @property
    def has_cover(self) -> bool:
        return bool(self.cover_object_key)

    @property
    def has_file(self) -> bool:
        """Whether the record has a file the public catalogue may offer.

        Lists annotate ``has_media`` instead, so this query runs only for one record.
        """
        annotated = getattr(self, "has_media", None)
        if annotated is not None:
            return bool(annotated)
        from apps.archive.models import deliverable  # the archive app depends on this one

        return deliverable(self.digital_objects.all()).exists()

    @property
    def indexing_failed(self) -> bool:
        return self.index_status == self.IndexStatus.FAILED

    def save(self, *args, **kwargs) -> None:
        """Keep the generated identifier stable and sync the configured taxonomy links."""
        if not self._state.adding:
            previous = Resource.objects.filter(pk=self.pk).first()
            if previous is not None and previous.identifier != self.identifier:
                raise ValidationError("A resource identifier cannot be changed.")
        if self.resource_type:
            configured = ResourceType.objects.filter(code=self.resource_type).first()
            if configured is not None:
                self.resource_type_ref = configured
            elif self.resource_type_ref_id:
                self.resource_type_ref = None
        super().save(*args, **kwargs)
        # Keep the legacy primary category represented in the M2M link when the
        # caller did not provide an explicit category list. This preserves older
        # clients without duplicating or overriding configured categories.
        if self.category and not self.categories.exists():
            configured_category = ResourceCategory.objects.filter(code=self.category).first()
            if configured_category is not None:
                self.categories.add(configured_category)

    @property
    def is_physical(self) -> bool:
        from .taxonomy import type_flags

        return type_flags(self)[0]

    @property
    def is_digital(self) -> bool:
        from .taxonomy import type_flags

        return type_flags(self)[1]

    @property
    def subject_codes(self) -> list[str]:
        codes: set[str] = set()
        if self.pk:
            # Use prefetched categories when available: list/search decisions must not
            # issue one query per resource.
            cache = getattr(self, "_prefetched_objects_cache", {})
            if "categories" in cache:
                codes.update(category.code for category in cache["categories"])
            else:
                codes.update(self.categories.values_list("code", flat=True))
        if self.category:
            codes.add(self.category)
        return sorted(codes)


class ResourceCreator(models.Model):
    """A creator with a role (author, editor, translator, ...)."""

    class Role(models.TextChoices):
        AUTHOR = "author", "Author"
        EDITOR = "editor", "Editor"
        TRANSLATOR = "translator", "Translator"
        ILLUSTRATOR = "illustrator", "Illustrator"
        COMPILER = "compiler", "Compiler"
        CONTRIBUTOR = "contributor", "Contributor"
        OTHER = "other", "Other"

    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="creators")
    name = models.CharField(max_length=255)
    role = models.CharField(max_length=32, choices=Role.choices, default=Role.AUTHOR)
    affiliation = models.CharField(max_length=255, blank=True)
    authority_record = models.ForeignKey(
        AuthorityRecord,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="creators",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return f"{self.name} ({self.role})"


class WorkflowStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    PUBLISHED = "published", "Published"
    WITHDRAWN = "withdrawn", "Withdrawn"


class Journal(models.Model):
    resource = models.OneToOneField(Resource, on_delete=models.CASCADE, related_name="journal")
    status = models.CharField(
        max_length=16, choices=WorkflowStatus.choices, default=WorkflowStatus.DRAFT
    )
    issn = models.CharField(max_length=32, blank=True)
    e_issn = models.CharField(max_length=32, blank=True)
    publisher = models.CharField(max_length=255, blank=True)
    frequency = models.CharField(max_length=64, blank=True)
    website = models.URLField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Journal: {self.resource.identifier}"


class Issue(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="issues")
    status = models.CharField(
        max_length=16, choices=WorkflowStatus.choices, default=WorkflowStatus.DRAFT
    )
    title = models.CharField(max_length=255, blank=True)
    volume = models.CharField(max_length=32, blank=True)
    issue_number = models.CharField(max_length=32, blank=True)
    publication_date = models.CharField(
        max_length=10, blank=True, default="", validators=[validate_publication_date]
    )
    original_calendar_label = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["publication_date", "id"]

    def __str__(self) -> str:
        return f"{self.journal.resource.identifier} vol {self.volume} no {self.issue_number}"


class Article(models.Model):
    Status = WorkflowStatus

    resource = models.OneToOneField(Resource, on_delete=models.CASCADE, related_name="article")
    journal = models.ForeignKey(
        Journal, null=True, blank=True, on_delete=models.SET_NULL, related_name="articles"
    )
    issue = models.ForeignKey(
        Issue, null=True, blank=True, on_delete=models.SET_NULL, related_name="articles"
    )
    volume = models.CharField(max_length=32, blank=True)
    issue_number = models.CharField(max_length=32, blank=True)
    first_page = models.CharField(max_length=32, blank=True)
    last_page = models.CharField(max_length=32, blank=True)
    abstract = models.TextField(blank=True)
    keywords = models.JSONField(default=list, blank=True)
    authors = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=16, choices=WorkflowStatus.choices, default=WorkflowStatus.DRAFT
    )
    peer_review_status = models.CharField(
        max_length=16, choices=WorkflowStatus.choices, default=WorkflowStatus.DRAFT
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Article: {self.resource.identifier}"

    def save(self, *args, **kwargs) -> None:
        """Keep the legacy peer-review field and ``status`` in step."""
        if self._state.adding:
            if (
                self.status == WorkflowStatus.DRAFT
                and self.peer_review_status != WorkflowStatus.DRAFT
            ):
                self.status = self.peer_review_status
            elif (
                self.peer_review_status == WorkflowStatus.DRAFT
                and self.status != WorkflowStatus.DRAFT
            ):
                self.peer_review_status = self.status
        else:
            previous = (
                Article.objects.filter(pk=self.pk).values("status", "peer_review_status").first()
            )
            if previous is not None:
                status_changed = self.status != previous["status"]
                peer_changed = self.peer_review_status != previous["peer_review_status"]
                if status_changed and not peer_changed:
                    self.peer_review_status = self.status
                elif peer_changed:
                    self.status = self.peer_review_status
        super().save(*args, **kwargs)


class Report(models.Model):
    Status = WorkflowStatus

    resource = models.OneToOneField(Resource, on_delete=models.CASCADE, related_name="report")
    series = models.CharField(max_length=255, blank=True)
    report_number = models.CharField(max_length=128, blank=True)
    issuing_body = models.CharField(max_length=255, blank=True)
    period = models.CharField(max_length=128, blank=True)
    version = models.CharField(max_length=32, blank=True, default="1.0")
    supersedes = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="superseded_by"
    )
    status = models.CharField(
        max_length=16, choices=WorkflowStatus.choices, default=WorkflowStatus.DRAFT
    )
    workflow_status = models.CharField(
        max_length=16, choices=WorkflowStatus.choices, default=WorkflowStatus.DRAFT
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Report: {self.resource.identifier}"

    def save(self, *args, **kwargs) -> None:
        """Keep ``workflow_status`` and ``status`` in step."""
        if self._state.adding:
            if self.status == WorkflowStatus.DRAFT and self.workflow_status != WorkflowStatus.DRAFT:
                self.status = self.workflow_status
            elif (
                self.workflow_status == WorkflowStatus.DRAFT and self.status != WorkflowStatus.DRAFT
            ):
                self.workflow_status = self.status
        else:
            previous = Report.objects.filter(pk=self.pk).values("status", "workflow_status").first()
            if previous is not None:
                status_changed = self.status != previous["status"]
                workflow_changed = self.workflow_status != previous["workflow_status"]
                if status_changed and not workflow_changed:
                    self.workflow_status = self.status
                elif workflow_changed:
                    self.status = self.workflow_status
        super().save(*args, **kwargs)
