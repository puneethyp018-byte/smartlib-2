from django.db import transaction
from django.utils import timezone

from catalogue.models import BookCopy

from .models import AuditFinding, AuditScan, StockAudit


class AuditError(Exception):
    pass


def scan_copy(audit, copy, user=None):
    """Record one tag. Returns (scan, created)."""
    if not audit.is_open:
        raise AuditError("This audit is closed.")
    scan, created = AuditScan.objects.get_or_create(audit=audit, copy=copy, defaults={"scanned_by": user})
    # A book found on the shelf that was marked missing earlier is back.
    if copy.status == BookCopy.MISSING:
        copy.status = BookCopy.AVAILABLE
        copy.save(update_fields=["status"])
    return scan, created


@transaction.atomic
def close_audit(audit):
    """Mark every shelf copy that was not scanned as MISSING and save the totals."""
    if not audit.is_open:
        raise AuditError("This audit is already closed.")
    scanned_ids = set(audit.scans.values_list("copy_id", flat=True))
    shelf = BookCopy.objects.filter(status=BookCopy.AVAILABLE)
    missing = shelf.exclude(id__in=scanned_ids)
    for copy in missing:
        AuditFinding.objects.create(audit=audit, copy=copy, previous_status=copy.status)
    missing_count = missing.update(status=BookCopy.MISSING)

    audit.expected_count = shelf.count() + missing_count  # shelf now excludes the missing ones
    audit.found_count = len(scanned_ids)
    audit.on_loan_count = BookCopy.objects.filter(status=BookCopy.ISSUED).count()
    audit.missing_count = missing_count
    audit.status = StockAudit.CLOSED
    audit.closed_on = timezone.now()
    audit.save()
    return audit
