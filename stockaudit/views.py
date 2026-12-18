from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from catalogue.models import BookCopy
from circulation.services import CirculationError, find_copy
from core.decorators import librarian_required

from .models import StockAudit
from .services import AuditError, close_audit, scan_copy


def academic_year_label(day=None):
    day = day or timezone.localdate()
    start = day.year if day.month >= 6 else day.year - 1  # academic year starts in June
    return f"{start}-{str(start + 1)[-2:]}"


@librarian_required
def audit_list(request):
    audits = StockAudit.objects.all()
    return render(request, "stockaudit/list.html", {
        "audits": audits, "open_audit": audits.filter(status=StockAudit.OPEN).first(),
        "suggested_year": academic_year_label(),
        "shelf_count": BookCopy.objects.filter(status=BookCopy.AVAILABLE).count(),
        "total_copies": BookCopy.objects.exclude(status=BookCopy.WITHDRAWN).count(),
        "missing": BookCopy.objects.filter(status=BookCopy.MISSING).count(),
        "last": audits.filter(status=StockAudit.CLOSED).first(),
    })


@librarian_required
@require_POST
def audit_start(request):
    if StockAudit.objects.filter(status=StockAudit.OPEN).exists():
        messages.error(request, "Finish the open audit first.")
        return redirect("stockaudit:list")
    audit = StockAudit.objects.create(
        academic_year=request.POST.get("academic_year") or academic_year_label(), started_by=request.user
    )
    messages.success(request, "Audit started. Scan every book on the shelves.")
    return redirect("stockaudit:detail", pk=audit.pk)


@librarian_required
def audit_detail(request, pk):
    audit = get_object_or_404(StockAudit, pk=pk)
    if request.method == "POST" and audit.is_open:
        codes = [c for c in request.POST.get("codes", "").split() if c]
        added, errors = 0, []
        for code in codes:
            try:
                _, created = scan_copy(audit, find_copy(code), request.user)
                added += int(created)
            except (CirculationError, AuditError) as err:
                errors.append(str(err))
        if added:
            messages.success(request, f"{added} book(s) scanned.")
        for err in errors[:3]:
            messages.error(request, err)
        return redirect("stockaudit:detail", pk=pk)
    shelf = BookCopy.objects.filter(status=BookCopy.AVAILABLE).count()
    scanned = audit.scans.count()
    return render(request, "stockaudit/detail.html", {
        "audit": audit, "scans": audit.scans.select_related("copy__book")[:15],
        "scanned": scanned, "shelf": shelf,
        "progress": int(scanned * 100 / shelf) if shelf else 100,
        "findings": audit.findings.select_related("copy__book__department") if not audit.is_open else None,
    })


@librarian_required
@require_POST
def audit_close(request, pk):
    audit = get_object_or_404(StockAudit, pk=pk)
    try:
        close_audit(audit)
        messages.success(request, f"Audit closed. {audit.missing_count} book(s) marked missing.")
    except AuditError as err:
        messages.error(request, str(err))
    return redirect("stockaudit:detail", pk=pk)
