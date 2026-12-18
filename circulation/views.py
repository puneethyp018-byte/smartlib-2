import time

from django.core.cache import cache

from django.contrib import messages
from django.contrib.auth import logout
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.decorators import any_role_required, librarian_required, member_required

from .models import Loan
from .services import (
    CirculationError, collect_fine, find_copy, find_member, generate_due_alerts,
    issue_book, outstanding_fines, renew_loan, return_book,
)

KIOSK_TIMEOUT = 180  # seconds a scanned ID card stays active at the kiosk


@librarian_required
def desk(request):
    member = None
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "issue":
                member = find_member(request.POST.get("member_id"))
                copy = find_copy(request.POST.get("rfid"))
                loan = issue_book(member, copy, Loan.DESK, issued_by=request.user)
                messages.success(request, f"Issued '{copy.book.title}' to {member.profile.display_name}. Due {loan.due_on:%d %b %Y}.")
            elif action == "return":
                loan = return_book(find_copy(request.POST.get("rfid")))
                note = f" Fine Rs. {loan.fine_amount} ({loan.days_overdue} days late)." if loan.fine_amount else " On time."
                messages.success(request, f"Returned '{loan.copy.book.title}' from {loan.member.profile.display_name}.{note}")
            elif action == "lookup":
                member = find_member(request.POST.get("member_id"))
        except CirculationError as err:
            messages.error(request, str(err))
        if action != "lookup":
            return redirect("circulation:desk")
    today = timezone.localdate()
    context = {
        "member": member,
        "member_loans": member.loans.filter(returned_on__isnull=True).select_related("copy__book") if member else None,
        "member_owed": outstanding_fines(member) if member else 0,
        "recent": Loan.objects.select_related("copy__book", "member__profile")
        .filter(Q(issued_on__date=today) | Q(returned_on__date=today))[:12],
    }
    return render(request, "circulation/desk.html", context)


@librarian_required
def loan_list(request):
    status = request.GET.get("status", "active")
    q = request.GET.get("q", "").strip()
    loans = Loan.objects.select_related("copy__book", "member__profile")
    today = timezone.localdate()
    if status == "active":
        loans = loans.filter(returned_on__isnull=True)
    elif status == "overdue":
        loans = loans.filter(returned_on__isnull=True, due_on__lt=today)
    elif status == "returned":
        loans = loans.filter(returned_on__isnull=False)
    if q:
        loans = loans.filter(
            Q(member__profile__member_id__icontains=q) | Q(copy__book__title__icontains=q)
            | Q(copy__rfid_tag__iexact=q) | Q(copy__accession_no__iexact=q)
        )
    return render(request, "circulation/loan_list.html", {
        "page": Paginator(loans, 15).get_page(request.GET.get("page")), "status": status, "q": q,
    })


@member_required
def my_loans(request):
    loans = request.user.loans.select_related("copy__book")
    from .models import Reservation

    return render(request, "circulation/my_loans.html", {
        "reservations": request.user.reservations.filter(status__in=Reservation.ACTIVE).select_related("book"),
        "active": loans.filter(returned_on__isnull=True).order_by("due_on"),
        "history": loans.filter(returned_on__isnull=False)[:25],
        "owed": outstanding_fines(request.user),
    })


@any_role_required
@require_POST
def renew(request, pk):
    loan = get_object_or_404(Loan, pk=pk)
    is_lib = request.user.profile.role == "LIBRARIAN"
    if loan.member != request.user and not is_lib:
        messages.error(request, "You can renew only your own books.")
    else:
        try:
            renew_loan(loan)
            messages.success(request, f"Renewed. New due date: {loan.due_on:%d %b %Y}.")
        except CirculationError as err:
            messages.error(request, str(err))
    return redirect("circulation:loans" if is_lib else "circulation:my_loans")


@librarian_required
def fines(request):
    unpaid = Loan.objects.filter(returned_on__isnull=False, fine_amount__gt=0, fine_paid_on__isnull=True)
    running = Loan.objects.filter(returned_on__isnull=True, due_on__lt=timezone.localdate())
    paid = Loan.objects.filter(fine_paid_on__isnull=False).order_by("-fine_paid_on")[:10]
    rel = ("copy__book", "member__profile")
    return render(request, "circulation/fines.html", {
        "unpaid": unpaid.select_related(*rel), "running": running.select_related(*rel),
        "paid": paid.select_related(*rel),
        "unpaid_total": sum(x.fine_amount for x in unpaid),
        "running_total": sum(x.current_fine for x in running),
    })


@librarian_required
@require_POST
def fine_collect(request, pk):
    loan = get_object_or_404(Loan, pk=pk)
    try:
        collect_fine(loan)
        messages.success(request, f"Collected Rs. {loan.fine_amount} from {loan.member.profile.display_name}. Receipt no. FN{loan.pk:05d}.")
    except CirculationError as err:
        messages.error(request, str(err))
    return redirect("circulation:fines")


@librarian_required
@require_POST
def run_alerts(request):
    count = generate_due_alerts()
    messages.success(request, f"{count} due alert(s) sent." if count else "No new alerts. Everyone is up to date.")
    return redirect(request.POST.get("next") or "core:dashboard")


# ----- Self-service kiosk: scan ID card, scan book, done. No librarian needed. -----

@librarian_required
@require_POST
def kiosk_launch(request):
    """The librarian turns a library computer into a kiosk. Their own login is closed first."""
    logout(request)
    request.session["kiosk_mode"] = True
    return redirect("circulation:kiosk")


PIN_TRIES = 3
PIN_LOCK_SECONDS = 300


def _kiosk_member(request):
    data = request.session.get("kiosk_member")
    if not data or time.time() - data["at"] > KIOSK_TIMEOUT:
        request.session.pop("kiosk_member", None)
        return None
    try:
        return find_member(data["id"])
    except CirculationError:
        return None


def _pin_locked(member_id):
    return cache.get(f"kiosk-lock-{member_id}") is not None


def _pin_failed(member_id):
    key = f"kiosk-fail-{member_id}"
    fails = cache.get(key, 0) + 1
    cache.set(key, fails, PIN_LOCK_SECONDS)
    if fails >= PIN_TRIES:
        cache.set(f"kiosk-lock-{member_id}", True, PIN_LOCK_SECONDS)
        cache.delete(key)
        return 0
    return PIN_TRIES - fails


def kiosk(request):
    """Self-service: scan ID card -> enter 4-digit PIN -> scan books. No librarian needed."""
    if not request.session.get("kiosk_mode"):
        return render(request, "circulation/kiosk_off.html", status=403)
    member = _kiosk_member(request)
    pending = request.session.get("kiosk_pending")  # card scanned, PIN not yet entered
    if pending and time.time() - pending["at"] > KIOSK_TIMEOUT:
        request.session.pop("kiosk_pending", None)
        pending = None
    if request.method == "POST":
        action = request.POST.get("action")
        result = None
        try:
            if action == "card":
                card = find_member(request.POST.get("code"))
                profile = card.profile
                if not profile.has_pin:
                    raise CirculationError("No kiosk PIN set. Sign in and set it under My profile, or ask the librarian.")
                if _pin_locked(profile.member_id):
                    raise CirculationError("Too many wrong PINs. This card is locked at the kiosk for 5 minutes.")
                request.session["kiosk_pending"] = {"id": profile.member_id, "at": time.time()}
                request.session.pop("kiosk_member", None)
            elif action == "pin" and pending:
                card = find_member(pending["id"])
                if _pin_locked(pending["id"]):
                    request.session.pop("kiosk_pending", None)
                    raise CirculationError("Too many wrong PINs. This card is locked at the kiosk for 5 minutes.")
                if card.profile.check_pin(request.POST.get("pin", "")):
                    cache.delete(f"kiosk-fail-{pending['id']}")
                    request.session.pop("kiosk_pending", None)
                    request.session["kiosk_member"] = {"id": pending["id"], "at": time.time()}
                    request.session["kiosk_log"] = []
                else:
                    left = _pin_failed(pending["id"])
                    if left == 0:
                        request.session.pop("kiosk_pending", None)
                        raise CirculationError("Wrong PIN 3 times. This card is locked at the kiosk for 5 minutes.")
                    raise CirculationError(f"Wrong PIN. {left} tr{'y' if left == 1 else 'ies'} left.")
            elif action == "book" and member:
                copy = find_copy(request.POST.get("code"))
                open_loan = copy.loans.filter(returned_on__isnull=True).first()
                if open_loan and open_loan.member == member:
                    loan = return_book(copy)
                    result = {"kind": "return", "title": copy.book.title,
                              "text": f"Returned. Fine Rs. {loan.fine_amount}" if loan.fine_amount else "Returned on time. Thank you!"}
                else:
                    loan = issue_book(member, copy, Loan.KIOSK)
                    result = {"kind": "issue", "title": copy.book.title, "text": f"Issued. Return by {loan.due_on:%d %b %Y}"}
                request.session["kiosk_member"]["at"] = time.time()
                log = request.session.get("kiosk_log", [])
                request.session["kiosk_log"] = [result] + log[:5]
                request.session.modified = True
            elif action == "done":
                for key in ("kiosk_member", "kiosk_log", "kiosk_pending"):
                    request.session.pop(key, None)
        except CirculationError as err:
            result = {"kind": "error", "title": "Not done", "text": str(err)}
        # Post/redirect/get, so a page refresh can never issue or return a book twice.
        request.session["kiosk_result"] = result
        return redirect("circulation:kiosk")
    result = request.session.pop("kiosk_result", None)
    context = {"member": member, "pending": pending if not member else None, "result": result,
               "log": request.session.get("kiosk_log", []), "timeout": KIOSK_TIMEOUT}
    if pending and not member:
        context["pending_name"] = find_member(pending["id"]).first_name
    if member:
        from .models import Reservation
        context["loans"] = member.loans.filter(returned_on__isnull=True).select_related("copy__book")
        context["owed"] = outstanding_fines(member)
        context["holds"] = member.reservations.filter(status=Reservation.READY).select_related("book")
    return render(request, "circulation/kiosk.html", context)


@require_POST
def kiosk_exit(request):
    request.session.flush()
    return redirect("accounts:login")


@librarian_required
def export_loans(request):
    from catalogue.csvio import csv_response

    loans = Loan.objects.select_related("copy__book", "member__profile").order_by("-issued_on")
    rows = ([l.copy.accession_no, l.copy.book.title, l.member.profile.member_id, l.member.profile.display_name,
             l.member.profile.get_role_display(), timezone.localtime(l.issued_on).strftime("%d-%m-%Y %H:%M"),
             l.due_on.strftime("%d-%m-%Y"),
             timezone.localtime(l.returned_on).strftime("%d-%m-%Y %H:%M") if l.returned_on else "",
             l.get_channel_display(), l.days_overdue, l.current_fine, "Yes" if l.fine_paid_on else "No"]
            for l in loans)  # noqa: E741
    header = ["Accession", "Book", "Member ID", "Member", "Role", "Issued", "Due", "Returned", "Channel",
              "Days late", "Fine (INR)", "Fine paid"]
    return csv_response("smartlib_loans", header, rows)


# ----- Reservations -----

@member_required
@require_POST
def reserve(request, book_id):
    from catalogue.models import Book

    from .services import reserve_book

    book = get_object_or_404(Book, pk=book_id)
    try:
        res = reserve_book(request.user, book)
        messages.success(request, f"Reserved. You are number {res.queue_position} in the queue.")
    except CirculationError as err:
        messages.error(request, str(err))
    return redirect("catalogue:book_detail", pk=book_id)


@any_role_required
@require_POST
def reservation_cancel(request, pk):
    from .models import Reservation
    from .services import cancel_reservation

    res = get_object_or_404(Reservation, pk=pk)
    is_lib = request.user.profile.role == "LIBRARIAN"
    if res.member != request.user and not is_lib:
        messages.error(request, "You can cancel only your own reservations.")
    else:
        try:
            cancel_reservation(res)
            messages.success(request, "Reservation cancelled.")
        except CirculationError as err:
            messages.error(request, str(err))
    return redirect(request.POST.get("next") or ("circulation:reservations" if is_lib else "circulation:my_loans"))


@librarian_required
def reservations(request):
    from .models import Reservation

    status = request.GET.get("status", "active")
    rows = Reservation.objects.select_related("book", "member__profile", "held_copy")
    rows = rows.filter(status__in=Reservation.ACTIVE) if status == "active" else rows.order_by("-created_on")
    return render(request, "circulation/reservations.html", {
        "rows": rows[:200], "status": status,
        "ready": Reservation.objects.filter(status=Reservation.READY).count(),
        "waiting": Reservation.objects.filter(status=Reservation.WAITING).count(),
    })
