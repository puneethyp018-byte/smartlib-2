"""Issue, return, renew and due alerts. Views and the kiosk call these functions."""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import Profile
from catalogue.models import BookCopy

from .models import Loan, Notification, Reservation

MAX_RENEWALS = 1
MAX_RESERVATIONS = 3
HOLD_DAYS = 3


class CirculationError(Exception):
    """A rule stopped the action. The message is shown to the user."""


def find_member(member_id):
    member_id = (member_id or "").strip().upper()
    try:
        profile = Profile.objects.select_related("user").get(member_id__iexact=member_id)
    except Profile.DoesNotExist as exc:
        raise CirculationError(f"No member with ID {member_id or '(blank)'}.") from exc
    if not profile.user.is_active:
        raise CirculationError("This member account is blocked. Please meet the librarian.")
    return profile.user


def find_copy(rfid_or_accession):
    code = (rfid_or_accession or "").strip().upper()
    copy = (
        BookCopy.objects.select_related("book")
        .filter(Q(rfid_tag=code) | Q(accession_no=code))
        .first()
    )
    if copy is None:
        raise CirculationError(f"No book found for tag {code or '(blank)'}.")
    return copy


def outstanding_fines(user):
    total = Decimal("0")
    for loan in user.loans.filter(fine_paid_on__isnull=True):
        total += loan.current_fine
    return total


def notify(user, title, message, level=Notification.INFO, key=""):
    """Create a notification once per key and email it if the user has an email."""
    try:
        with transaction.atomic():
            note = Notification.objects.create(
                user=user, title=title, message=message, level=level, key=key
            )
    except IntegrityError:
        return None
    if user.email:
        name = user.first_name or "Member"
        body = (f"Dear {name},\n\n{message}\n\nYou can see your books and dues any time in SmartLib "
                f"(My books & dues).\n\nRegards,\nCollege Library\n\n-- This is an automatic message from SmartLib.")
        send_mail(f"Library: {title}", body, None, [user.email], fail_silently=True)
    return note


@transaction.atomic
def issue_book(member, copy, channel=Loan.DESK, issued_by=None):
    copy = BookCopy.objects.select_for_update().get(pk=copy.pk)
    profile = member.profile
    hold = None
    if copy.status == BookCopy.ON_HOLD:
        hold = Reservation.objects.filter(held_copy=copy, status=Reservation.READY).first()
        if hold is None or hold.member_id != member.pk:
            raise CirculationError(f"This copy of '{copy.book.title}' is kept for another member's reservation.")
    elif copy.status != BookCopy.AVAILABLE:
        raise CirculationError(f"'{copy.book.title}' is {copy.get_status_display().lower()}, not available.")
    if copy.book.section == copy.book.REFERENCE:
        raise CirculationError("Reference books are for reading in the library only.")
    open_count = member.loans.filter(returned_on__isnull=True).count()
    if open_count >= profile.max_books:
        raise CirculationError(f"Limit reached: {profile.role.title()}s can hold {profile.max_books} books.")
    if member.loans.filter(returned_on__isnull=True, due_on__lt=timezone.localdate()).exists():
        raise CirculationError("Please return your overdue book(s) first.")
    owed = outstanding_fines(member)
    if owed > settings.FINE_BLOCK_LIMIT:
        raise CirculationError(f"Unpaid fine of Rs. {owed} is above Rs. {settings.FINE_BLOCK_LIMIT}. Please pay first.")

    loan = Loan.objects.create(
        copy=copy,
        member=member,
        due_on=timezone.localdate() + timedelta(days=profile.loan_days),
        channel=channel,
        issued_by=issued_by,
        fine_per_day=profile.fine_per_day,
    )
    copy.status = BookCopy.ISSUED
    copy.save(update_fields=["status"])
    if hold:
        hold.status = Reservation.COLLECTED
        hold.save(update_fields=["status"])
    notify(
        member,
        "Book issued",
        f"'{copy.book.title}' issued. Please return by {loan.due_on:%d %b %Y}.",
        Notification.SUCCESS,
    )
    return loan


@transaction.atomic
def return_book(copy):
    copy = BookCopy.objects.select_for_update().get(pk=copy.pk)
    loan = copy.loans.filter(returned_on__isnull=True).select_related("member").first()
    if loan is None:
        raise CirculationError(f"'{copy.book.title}' is not issued to anyone.")
    loan.returned_on = timezone.now()
    loan.fine_amount = loan.fine_per_day * loan.days_overdue
    loan.save(update_fields=["returned_on", "fine_amount"])
    copy.status = BookCopy.AVAILABLE
    copy.save(update_fields=["status"])
    offer_copy(copy)
    if loan.fine_amount > 0:
        notify(
            loan.member,
            "Late return fine",
            f"'{copy.book.title}' was {loan.days_overdue} day(s) late. Fine: Rs. {loan.fine_amount}.",
            Notification.DANGER,
        )
    else:
        notify(loan.member, "Book returned", f"Thank you for returning '{copy.book.title}' on time.", Notification.SUCCESS)
    return loan


@transaction.atomic
def renew_loan(loan):
    if not loan.is_open:
        raise CirculationError("This book is already returned.")
    if loan.is_overdue:
        raise CirculationError("Overdue books cannot be renewed. Please return it.")
    if loan.renewals >= MAX_RENEWALS:
        raise CirculationError("You have already renewed this book once.")
    loan.due_on = loan.due_on + timedelta(days=loan.member.profile.loan_days)
    loan.renewals += 1
    loan.save(update_fields=["due_on", "renewals"])
    return loan


@transaction.atomic
def collect_fine(loan):
    if loan.is_open:
        raise CirculationError("Return the book first, then collect the fine.")
    if loan.fine_paid_on or loan.fine_amount <= 0:
        raise CirculationError("No fine is due on this loan.")
    loan.fine_paid_on = timezone.now()
    loan.save(update_fields=["fine_paid_on"])
    return loan


def generate_due_alerts(users=None):
    """Create due-soon, due-today and overdue alerts. Safe to run many times a day."""
    expire_holds()
    today = timezone.localdate()
    loans = Loan.objects.filter(returned_on__isnull=True).select_related("copy__book", "member")
    if users is not None:
        loans = loans.filter(member__in=users)
    created = 0
    for loan in loans:
        title = loan.copy.book.title
        left = (loan.due_on - today).days
        if left < 0:
            note = notify(
                loan.member,
                "Book overdue",
                f"'{title}' is {-left} day(s) overdue. Fine so far: Rs. {loan.current_fine}.",
                Notification.DANGER,
                key=f"overdue-{loan.pk}-{today:%Y%m%d}",
            )
        elif left == 0:
            note = notify(
                loan.member, "Due today", f"'{title}' is due today. Return or renew it to avoid a fine.",
                Notification.WARNING, key=f"due-today-{loan.pk}",
            )
        elif left <= settings.DUE_SOON_DAYS:
            note = notify(
                loan.member, "Due soon", f"'{title}' is due on {loan.due_on:%d %b} ({left} day(s) left).",
                Notification.WARNING, key=f"due-soon-{loan.pk}",
            )
        else:
            note = None
        created += 1 if note else 0
    return created


# ----- Reservations -----

def offer_copy(copy):
    """Give a free copy to the first member waiting for this book. Returns the reservation or None."""
    res = (Reservation.objects.select_for_update().filter(book_id=copy.book_id, status=Reservation.WAITING)
           .select_related("member").order_by("created_on").first())
    if res is None:
        return None
    today = timezone.localdate()
    res.status = Reservation.READY
    res.held_copy = copy
    res.ready_on = timezone.now()
    res.hold_until = today + timedelta(days=HOLD_DAYS)
    res.save(update_fields=["status", "held_copy", "ready_on", "hold_until"])
    copy.status = BookCopy.ON_HOLD
    copy.save(update_fields=["status"])
    notify(res.member, "Reserved book ready",
           f"'{copy.book.title}' is kept for you until {res.hold_until:%d %b %Y}. Scan it at the kiosk or desk to borrow.",
           Notification.SUCCESS, key=f"hold-ready-{res.pk}")
    return res


@transaction.atomic
def offer_available_copies(book):
    """After new copies arrive, serve the waiting queue first."""
    for copy in BookCopy.objects.select_for_update().filter(book=book, status=BookCopy.AVAILABLE):
        if offer_copy(copy) is None:
            break


@transaction.atomic
def reserve_book(member, book):
    if book.section == book.REFERENCE:
        raise CirculationError("Reference books cannot be reserved; read them in the library.")
    if BookCopy.objects.filter(book=book, status=BookCopy.AVAILABLE).exists():
        raise CirculationError("A copy is on the shelf now. Take it and scan it at the kiosk.")
    if member.loans.filter(copy__book=book, returned_on__isnull=True).exists():
        raise CirculationError("You already have this book.")
    active = member.reservations.filter(status__in=Reservation.ACTIVE)
    if active.filter(book=book).exists():
        raise CirculationError("You have already reserved this book.")
    if active.count() >= MAX_RESERVATIONS:
        raise CirculationError(f"You can reserve up to {MAX_RESERVATIONS} books at a time.")
    res = Reservation.objects.create(book=book, member=member)
    notify(member, "Book reserved", f"You are number {res.queue_position} in the queue for '{book.title}'. "
                                    "We will alert you when a copy is kept for you.", Notification.INFO)
    return res


@transaction.atomic
def cancel_reservation(res):
    if res.status not in Reservation.ACTIVE:
        raise CirculationError("This reservation is already closed.")
    copy = res.held_copy if res.status == Reservation.READY else None
    res.status = Reservation.CANCELLED
    res.save(update_fields=["status"])
    if copy:
        copy.status = BookCopy.AVAILABLE
        copy.save(update_fields=["status"])
        offer_copy(copy)
    return res


@transaction.atomic
def expire_holds():
    """Holds not collected in time go to the next member in the queue."""
    count = 0
    for res in Reservation.objects.select_for_update().filter(status=Reservation.READY,
                                                               hold_until__lt=timezone.localdate()):
        res.status = Reservation.EXPIRED
        res.save(update_fields=["status"])
        notify(res.member, "Reservation expired", f"You did not collect '{res.book.title}' in time.",
               Notification.WARNING, key=f"hold-expired-{res.pk}")
        if res.held_copy:
            res.held_copy.status = BookCopy.AVAILABLE
            res.held_copy.save(update_fields=["status"])
            offer_copy(res.held_copy)
        count += 1
    return count
