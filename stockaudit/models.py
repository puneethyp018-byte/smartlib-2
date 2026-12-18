"""Yearly stock audit: scan every RFID tag on the shelves, then list what is missing."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from catalogue.models import BookCopy


class StockAudit(models.Model):
    OPEN = "OPEN"
    CLOSED = "CLOSED"

    academic_year = models.CharField(max_length=9, help_text="e.g. 2026-27")
    started_on = models.DateTimeField(default=timezone.now)
    closed_on = models.DateTimeField(null=True, blank=True)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=6, choices=[(OPEN, "Open"), (CLOSED, "Closed")], default=OPEN)
    notes = models.TextField(blank=True)
    # Filled when the audit is closed.
    expected_count = models.PositiveIntegerField(default=0)
    found_count = models.PositiveIntegerField(default=0)
    on_loan_count = models.PositiveIntegerField(default=0)
    missing_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-started_on"]

    def __str__(self):
        return f"Stock audit {self.academic_year}"

    @property
    def is_open(self):
        return self.status == self.OPEN


class AuditScan(models.Model):
    audit = models.ForeignKey(StockAudit, on_delete=models.CASCADE, related_name="scans")
    copy = models.ForeignKey(BookCopy, on_delete=models.CASCADE, related_name="audit_scans")
    scanned_on = models.DateTimeField(auto_now_add=True)
    scanned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-scanned_on"]
        constraints = [models.UniqueConstraint(fields=["audit", "copy"], name="scan_once_per_audit")]


class AuditFinding(models.Model):
    """Copies the audit could not find, saved when the audit closes."""

    audit = models.ForeignKey(StockAudit, on_delete=models.CASCADE, related_name="findings")
    copy = models.ForeignKey(BookCopy, on_delete=models.CASCADE)
    previous_status = models.CharField(max_length=10)

    class Meta:
        ordering = ["copy__accession_no"]
