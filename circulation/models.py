"""Loans (issue / return), fines and due-alert notifications."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from catalogue.models import BookCopy


class Loan(models.Model):
    DESK = "DESK"
    KIOSK = "KIOSK"
    CHANNEL_CHOICES = [(DESK, "Library desk"), (KIOSK, "Self-service kiosk")]

    copy = models.ForeignKey(BookCopy, on_delete=models.PROTECT, related_name="loans")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loans"
    )
    issued_on = models.DateTimeField(default=timezone.now)
    due_on = models.DateField()
    returned_on = models.DateTimeField(null=True, blank=True)
    channel = models.CharField(max_length=5, choices=CHANNEL_CHOICES, default=DESK)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="loans_issued",
    )
    fine_per_day = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    fine_amount = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    fine_paid_on = models.DateTimeField(null=True, blank=True)
    renewals = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-issued_on"]
        constraints = [
            models.UniqueConstraint(
                fields=["copy"],
                condition=models.Q(returned_on__isnull=True),
                name="one_open_loan_per_copy",
            )
        ]

    def __str__(self):
        return f"{self.copy} -> {self.member}"

    @property
    def is_open(self):
        return self.returned_on is None

    @property
    def days_overdue(self):
        end = timezone.localdate(self.returned_on) if self.returned_on else timezone.localdate()
        return max((end - self.due_on).days, 0)

    @property
    def is_overdue(self):
        return self.is_open and self.days_overdue > 0

    @property
    def days_left(self):
        return (self.due_on - timezone.localdate()).days

    @property
    def current_fine(self):
        """Fine so far: stored after return, running total while still out."""
        if not self.is_open:
            return self.fine_amount
        return self.fine_per_day * self.days_overdue

    @property
    def fine_due(self):
        if self.fine_paid_on:
            return Decimal("0")
        return self.current_fine


class Notification(models.Model):
    INFO = "info"
    WARNING = "warning"
    DANGER = "danger"
    SUCCESS = "success"
    LEVEL_CHOICES = [(INFO, "Info"), (WARNING, "Warning"), (DANGER, "Danger"), (SUCCESS, "Success")]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    title = models.CharField(max_length=120)
    message = models.CharField(max_length=300)
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default=INFO)
    key = models.CharField(max_length=80, blank=True, help_text="Stops duplicate alerts")
    created_on = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_on"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "key"], condition=~models.Q(key=""), name="unique_alert_key"
            )
        ]

    def __str__(self):
        return self.title


class Reservation(models.Model):
    """A member queues for a book when every copy is out. The next returned copy is held for them."""

    WAITING = "WAITING"
    READY = "READY"
    COLLECTED = "COLLECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    STATUS_CHOICES = [
        (WAITING, "Waiting"), (READY, "Ready to collect"), (COLLECTED, "Collected"),
        (CANCELLED, "Cancelled"), (EXPIRED, "Expired"),
    ]
    ACTIVE = (WAITING, READY)

    book = models.ForeignKey("catalogue.Book", on_delete=models.CASCADE, related_name="reservations")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reservations")
    status = models.CharField(max_length=9, choices=STATUS_CHOICES, default=WAITING)
    created_on = models.DateTimeField(auto_now_add=True)
    held_copy = models.ForeignKey(BookCopy, null=True, blank=True, on_delete=models.SET_NULL, related_name="holds")
    ready_on = models.DateTimeField(null=True, blank=True)
    hold_until = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["created_on"]
        constraints = [
            models.UniqueConstraint(fields=["book", "member"], condition=models.Q(status__in=["WAITING", "READY"]),
                                    name="one_active_reservation_per_book"),
        ]

    def __str__(self):
        return f"{self.member} reserved {self.book}"

    @property
    def queue_position(self):
        if self.status != self.WAITING:
            return 0
        return Reservation.objects.filter(book=self.book, status=self.WAITING, created_on__lte=self.created_on).count()
