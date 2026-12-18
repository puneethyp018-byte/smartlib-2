"""Books, physical copies (RFID tagged), currencies and staff recommendations."""
import hashlib
import secrets
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from accounts.models import Department


class Currency(models.Model):
    """Exchange rate used to convert imported book prices into Indian Rupees."""

    code = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=40)
    symbol = models.CharField(max_length=5)
    rate_to_inr = models.DecimalField(
        max_digits=12, decimal_places=4, help_text="1 unit of this currency in Rupees"
    )
    updated_on = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name_plural = "currencies"

    def __str__(self):
        return f"{self.code} ({self.symbol})"

    def to_inr(self, amount):
        value = Decimal(amount) * self.rate_to_inr
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class Book(models.Model):
    """A title in the catalogue. Physical items are BookCopy rows."""

    DEPARTMENT = "DEPT"
    MAGAZINE = "MAG"
    EXAM = "EXAM"
    REFERENCE = "REF"
    SECTION_CHOICES = [
        (DEPARTMENT, "Department books"),
        (MAGAZINE, "Magazines"),
        (EXAM, "Competitive exams"),
        (REFERENCE, "Reference"),
    ]

    title = models.CharField(max_length=200)
    author = models.CharField(max_length=150)
    publisher = models.CharField(max_length=120, blank=True)
    isbn = models.CharField("ISBN / ISSN", max_length=20, blank=True)
    edition = models.CharField(max_length=30, default="1st")
    volume = models.CharField(max_length=30, blank=True, help_text="e.g. Vol 2, or Issue for magazines")
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    section = models.CharField(max_length=4, choices=SECTION_CHOICES, default=DEPARTMENT)
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="books"
    )
    subject = models.CharField(max_length=100)
    exam = models.CharField(
        max_length=60, blank=True, help_text="For competitive exam books, e.g. GATE, UPSC"
    )
    shelf = models.CharField(max_length=30, blank=True, help_text="Rack / shelf location")
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="books")
    price_original = models.DecimalField("price", max_digits=10, decimal_places=2)
    price_inr = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=0)
    description = models.TextField(blank=True)
    cover = models.ImageField(upload_to="covers/", blank=True, help_text="Front cover photo (JPG or PNG)")
    created_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title", "edition"]

    def __str__(self):
        return f"{self.title} ({self.edition} ed.)"

    def clean(self):
        if self.section == self.DEPARTMENT and not self.department_id:
            raise ValidationError({"department": "Department books need a department."})
        if self.section == self.EXAM and not self.exam:
            raise ValidationError({"exam": "Say which exam this book is for."})

    def save(self, *args, **kwargs):
        # Imported books: convert the foreign price into Rupees automatically.
        self.price_inr = self.currency.to_inr(self.price_original)
        super().save(*args, **kwargs)

    @property
    def is_imported(self):
        return self.currency.code != "INR"

    @property
    def cover_hue(self):
        digest = hashlib.md5(self.title.encode(), usedforsecurity=False).hexdigest()
        return int(digest[:4], 16) % 360

    @property
    def available_count(self):
        return self.copies.filter(status=BookCopy.AVAILABLE).count()

    @property
    def total_count(self):
        return self.copies.exclude(status=BookCopy.WITHDRAWN).count()


def new_rfid_tag():
    """A 24-hex-digit EPC-style tag id, like the ones printed on UHF RFID labels."""
    while True:
        tag = "E280" + secrets.token_hex(10).upper()
        if not BookCopy.objects.filter(rfid_tag=tag).exists():
            return tag


def next_accession_no():
    last = BookCopy.objects.order_by("-id").first()
    number = (last.id if last else 0) + 1
    while BookCopy.objects.filter(accession_no=f"ACC{number:06d}").exists():
        number += 1
    return f"ACC{number:06d}"


class BookCopy(models.Model):
    """One physical book with its own RFID tag."""

    AVAILABLE = "AVAILABLE"
    ISSUED = "ISSUED"
    ON_HOLD = "ON_HOLD"
    MISSING = "MISSING"
    DAMAGED = "DAMAGED"
    LOST = "LOST"
    WITHDRAWN = "WITHDRAWN"
    STATUS_CHOICES = [
        (AVAILABLE, "Available"),
        (ISSUED, "Issued"),
        (ON_HOLD, "On hold for a reservation"),
        (MISSING, "Missing"),
        (DAMAGED, "Damaged"),
        (LOST, "Lost"),
        (WITHDRAWN, "Withdrawn"),
    ]

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="copies")
    rfid_tag = models.CharField("RFID tag", max_length=32, unique=True)
    accession_no = models.CharField(max_length=20, unique=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=AVAILABLE)
    added_on = models.DateField(default=timezone.localdate)
    purchase = models.ForeignKey(
        "finance.Purchase", null=True, blank=True, on_delete=models.SET_NULL, related_name="copies"
    )

    class Meta:
        ordering = ["accession_no"]
        verbose_name_plural = "book copies"

    def __str__(self):
        return f"{self.accession_no} - {self.book.title}"

    def save(self, *args, **kwargs):
        if not self.rfid_tag:
            self.rfid_tag = new_rfid_tag()
        if not self.accession_no:
            self.accession_no = next_accession_no()
        self.rfid_tag = self.rfid_tag.strip().upper()
        super().save(*args, **kwargs)


class Recommendation(models.Model):
    """A staff member recommends a book for a subject."""

    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recommendations"
    )
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="recommendations")
    subject = models.CharField(max_length=100)
    note = models.CharField(max_length=250, blank=True)
    created_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_on"]
        constraints = [
            models.UniqueConstraint(fields=["staff", "book"], name="one_recommendation_per_book")
        ]

    def __str__(self):
        return f"{self.book} recommended by {self.staff}"


class BookRequest(models.Model):
    """Staff ask the library to buy a book."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    STATUS_CHOICES = [(PENDING, "Pending"), (APPROVED, "Approved"), (REJECTED, "Rejected")]

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="book_requests"
    )
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=150)
    edition = models.CharField(max_length=30, blank=True)
    copies = models.PositiveSmallIntegerField(default=1)
    reason = models.CharField(max_length=250)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    librarian_note = models.CharField(max_length=250, blank=True)
    created_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_on"]

    def __str__(self):
        return self.title
