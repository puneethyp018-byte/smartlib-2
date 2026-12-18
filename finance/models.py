"""Financial year budget, book purchases and other library spending."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from catalogue.models import Book, Currency


class FinancialYear(models.Model):
    """Indian financial year, e.g. 2026-27 runs 1 Apr 2026 to 31 Mar 2027."""

    name = models.CharField(max_length=9, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    budget = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"FY {self.name}"

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError("End date must be after start date.")
        clash = FinancialYear.objects.filter(
            start_date__lte=self.end_date, end_date__gte=self.start_date
        ).exclude(pk=self.pk)
        if self.start_date and self.end_date and clash.exists():
            raise ValidationError("These dates overlap another financial year.")

    @classmethod
    def for_date(cls, day=None):
        day = day or timezone.localdate()
        return cls.objects.filter(start_date__lte=day, end_date__gte=day).first()

    @property
    def is_current(self):
        return self.start_date <= timezone.localdate() <= self.end_date

    @property
    def books_spent(self):
        return self.purchases.aggregate(t=Sum("total_inr"))["t"] or Decimal("0")

    @property
    def other_spent(self):
        return self.expenses.aggregate(t=Sum("amount_inr"))["t"] or Decimal("0")

    @property
    def total_spent(self):
        return self.books_spent + self.other_spent

    @property
    def balance(self):
        return self.budget - self.total_spent

    @property
    def books_bought(self):
        return self.purchases.aggregate(t=Sum("quantity"))["t"] or 0

    @property
    def titles_bought(self):
        return self.purchases.values("book").distinct().count()

    @property
    def used_percent(self):
        if not self.budget:
            return 0
        return min(int(self.total_spent * 100 / self.budget), 100)

    @property
    def fines_collected(self):
        from circulation.models import Loan

        return (
            Loan.objects.filter(
                fine_paid_on__date__gte=self.start_date, fine_paid_on__date__lte=self.end_date
            ).aggregate(t=Sum("fine_amount"))["t"]
            or Decimal("0")
        )


class Purchase(models.Model):
    """Books bought from a vendor. Saving through services.record_purchase adds RFID copies."""

    financial_year = models.ForeignKey(
        FinancialYear, on_delete=models.PROTECT, related_name="purchases"
    )
    date = models.DateField(default=timezone.localdate)
    vendor = models.CharField(max_length=120)
    invoice_no = models.CharField(max_length=40)
    book = models.ForeignKey(Book, on_delete=models.PROTECT, related_name="purchases")
    quantity = models.PositiveSmallIntegerField()
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    exchange_rate = models.DecimalField(max_digits=12, decimal_places=4, editable=False)
    total_inr = models.DecimalField(max_digits=12, decimal_places=2, editable=False)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL
    )

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.invoice_no}: {self.quantity} x {self.book.title}"

    def save(self, *args, **kwargs):
        # Keep the rate used on the purchase day, so later rate changes do not alter old bills.
        if not self.exchange_rate:
            self.exchange_rate = self.currency.rate_to_inr
        self.total_inr = (self.unit_price * self.quantity * self.exchange_rate).quantize(Decimal("0.01"))
        super().save(*args, **kwargs)


class Expense(models.Model):
    """Other spending: journal subscriptions, RFID labels, furniture."""

    CATEGORY_CHOICES = [
        ("SUBSCRIPTION", "Journal / e-resource subscription"),
        ("EQUIPMENT", "Equipment and RFID"),
        ("MAINTENANCE", "Binding and maintenance"),
        ("OTHER", "Other"),
    ]
    financial_year = models.ForeignKey(
        FinancialYear, on_delete=models.PROTECT, related_name="expenses"
    )
    date = models.DateField(default=timezone.localdate)
    title = models.CharField(max_length=150)
    category = models.CharField(max_length=15, choices=CATEGORY_CHOICES, default="OTHER")
    amount_inr = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return self.title
