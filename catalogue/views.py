import json
import urllib.request
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Department
from core.decorators import any_role_required, librarian_required, role_required

from .forms import BookForm, BookRequestForm, CopyAddForm, CurrencyForm, RecommendationForm
from .models import Book, BookCopy, BookRequest, Currency, Recommendation

AVAILABLE = Q(copies__status=BookCopy.AVAILABLE)
SECTION_TITLES = {
    "MAG": ("Magazines", "Latest issues of technical and general magazines", "magazine"),
    "EXAM": ("Competitive exams", "GATE, UPSC, CAT, GRE and placement preparation", "exam"),
    "REF": ("Reference", "Read-in-library only: dictionaries, handbooks, standards", "bookmark"),
    "DEPT": ("Department books", "Text and reference books shelved department-wise", "building"),
}


def with_counts(qs):
    return qs.annotate(
        avail=Count("copies", filter=AVAILABLE, distinct=True),
        total=Count("copies", filter=~Q(copies__status=BookCopy.WITHDRAWN), distinct=True),
    )


@any_role_required
def book_list(request):
    books = with_counts(Book.objects.select_related("department", "currency"))
    f = {k: request.GET.get(k, "").strip() for k in ("q", "section", "department", "subject", "exam")}
    if f["q"]:
        books = books.filter(
            Q(title__icontains=f["q"]) | Q(author__icontains=f["q"]) | Q(isbn__icontains=f["q"])
            | Q(subject__icontains=f["q"]) | Q(copies__rfid_tag__iexact=f["q"])
            | Q(copies__accession_no__iexact=f["q"])
        ).distinct()
    if f["section"]:
        books = books.filter(section=f["section"])
    if f["department"]:
        books = books.filter(department_id=f["department"])
    if f["subject"]:
        books = books.filter(subject=f["subject"])
    if f["exam"]:
        books = books.filter(exam=f["exam"])
    if request.GET.get("available"):
        books = books.filter(avail__gt=0)
    if request.GET.get("imported"):
        books = books.exclude(currency__code="INR")
    sort = request.GET.get("sort", "title")
    books = books.order_by({"new": "-created_on", "popular": "-total", "title": "title"}.get(sort, "title"))

    header = SECTION_TITLES.get(f["section"], ("Catalogue", "Search every book, magazine and exam guide", "books"))
    dept = Department.objects.filter(pk=f["department"]).first() if f["department"].isdigit() else None
    if dept:
        header = (dept.name, f"Shelved at {dept.block or 'the department rack'}", "building")
    exams = Book.objects.filter(section="EXAM").values_list("exam", flat=True).distinct().order_by("exam")
    return render(request, "catalogue/book_list.html", {
        "page": Paginator(books, 12).get_page(request.GET.get("page")),
        "f": f, "header": header, "sort": sort,
        "departments": Department.objects.all(),
        "subjects": Book.objects.values_list("subject", flat=True).distinct().order_by("subject"),
        "exams": exams, "sections": Book.SECTION_CHOICES,
    })


@any_role_required
def departments(request):
    depts = Department.objects.annotate(
        titles=Count("books", distinct=True),
        copies=Count("books__copies", distinct=True),
        avail=Count("books__copies", filter=Q(books__copies__status=BookCopy.AVAILABLE), distinct=True),
    )
    sections = [
        (code, *SECTION_TITLES[code], with_counts(Book.objects.filter(section=code)).count())
        for code in ("MAG", "EXAM", "REF")
    ]
    return render(request, "catalogue/departments.html", {"depts": depts, "sections": sections})


@any_role_required
def book_detail(request, pk):
    book = get_object_or_404(with_counts(Book.objects.select_related("department", "currency")), pk=pk)
    copies = book.copies.all()
    holders = {}
    if request.user.profile.role == "LIBRARIAN":
        from circulation.models import Loan

        for loan in Loan.objects.filter(copy__book=book, returned_on__isnull=True).select_related("member__profile"):
            holders[loan.copy_id] = loan
    popular = (
        with_counts(Book.objects.filter(subject=book.subject).exclude(pk=book.pk))
        .annotate(loan_count=Count("copies__loans", distinct=True)).order_by("-loan_count")[:5]
    )
    other_editions = with_counts(Book.objects.filter(title__iexact=book.title).exclude(pk=book.pk))
    my_rec = book.recommendations.filter(staff=request.user).first()
    from circulation.models import Reservation
    queue = book.reservations.filter(status=Reservation.WAITING).count()
    my_res = book.reservations.filter(member=request.user, status__in=Reservation.ACTIVE).first()
    has_loan = book.copies.filter(loans__member=request.user, loans__returned_on__isnull=True).exists()
    return render(request, "catalogue/book_detail.html", {
        "book": book, "copies": [(c, holders.get(c.pk)) for c in copies],
        "popular": popular, "other_editions": other_editions,
        "recs": book.recommendations.select_related("staff__profile"),
        "ebooks": book.ebooks.all(), "my_rec": my_rec,
        "rec_form": RecommendationForm(initial={"subject": book.subject}),
        "times_borrowed": book.copies.aggregate(n=Count("loans"))["n"],
        "queue": queue, "my_res": my_res, "has_loan": has_loan,
    })


@librarian_required
def book_form(request, pk=None):
    book = get_object_or_404(Book, pk=pk) if pk else None
    form = BookForm(request.POST or None, request.FILES or None, instance=book)
    if request.method == "POST" and form.is_valid():
        book = form.save()
        messages.success(request, f"Saved '{book.title}'. Price in Rupees: Rs. {book.price_inr}.")
        if pk is None:
            return redirect("catalogue:copies_add", pk=book.pk)
        return redirect("catalogue:book_detail", pk=book.pk)
    rates = {c.pk: str(c.rate_to_inr) for c in Currency.objects.all()}
    return render(request, "catalogue/book_form.html", {"form": form, "book": book, "rates_json": json.dumps(rates)})


@librarian_required
def copies_add(request, pk):
    book = get_object_or_404(Book, pk=pk)
    form = CopyAddForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        tags = form.cleaned_data["tag_list"] or [""] * form.cleaned_data["count"]
        with transaction.atomic():
            for tag in tags:
                BookCopy.objects.create(book=book, rfid_tag=tag)
        from circulation.services import offer_available_copies
        offer_available_copies(book)
        messages.success(request, f"Added {len(tags)} RFID-tagged cop{'y' if len(tags) == 1 else 'ies'}.")
        return redirect("catalogue:book_detail", pk=book.pk)
    return render(request, "catalogue/copies_add.html", {"form": form, "book": book})


@librarian_required
@require_POST
def copy_status(request, pk):
    copy = get_object_or_404(BookCopy, pk=pk)
    status = request.POST.get("status")
    allowed = {BookCopy.AVAILABLE, BookCopy.DAMAGED, BookCopy.LOST, BookCopy.WITHDRAWN}
    if copy.status == BookCopy.ISSUED:
        messages.error(request, "This copy is issued. Return it first.")
    elif status in allowed:
        copy.status = status
        copy.save(update_fields=["status"])
        messages.success(request, f"{copy.accession_no} marked {copy.get_status_display().lower()}.")
    return redirect("catalogue:book_detail", pk=copy.book_id)


@any_role_required
def recommendations(request):
    subject = request.GET.get("subject", "")
    subjects = Book.objects.values_list("subject", flat=True).distinct().order_by("subject")
    if not subject and request.user.profile.department:
        busiest = (
            Book.objects.filter(department=request.user.profile.department).values("subject")
            .annotate(n=Count("copies__loans")).order_by("-n", "subject")
        )
        subject = busiest[0]["subject"] if busiest else ""
    popular = with_counts(Book.objects.filter(subject=subject)).annotate(
        loan_count=Count("copies__loans", distinct=True)
    ).order_by("-loan_count", "title")[:8] if subject else []
    picks = Recommendation.objects.select_related("book", "staff__profile")
    if subject:
        picks = picks.filter(subject=subject)
    trending = Book.objects.annotate(loan_count=Count("copies__loans")).filter(loan_count__gt=0).order_by("-loan_count")[:5]
    return render(request, "catalogue/recommendations.html", {
        "subject": subject, "subjects": subjects, "popular": popular, "picks": picks[:12], "trending": trending,
    })


@role_required("STAFF")
@require_POST
def recommend(request, pk):
    book = get_object_or_404(Book, pk=pk)
    form = RecommendationForm(request.POST)
    if form.is_valid():
        Recommendation.objects.update_or_create(
            staff=request.user, book=book,
            defaults={"subject": form.cleaned_data["subject"], "note": form.cleaned_data["note"]},
        )
        messages.success(request, "Your recommendation is now visible to students.")
    return redirect("catalogue:book_detail", pk=pk)


@role_required("STAFF")
@require_POST
def unrecommend(request, pk):
    Recommendation.objects.filter(staff=request.user, book_id=pk).delete()
    messages.info(request, "Recommendation removed.")
    return redirect("catalogue:book_detail", pk=pk)


@role_required("STAFF", "LIBRARIAN")
def book_requests(request):
    is_lib = request.user.profile.role == "LIBRARIAN"
    form = None
    if not is_lib:
        form = BookRequestForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            req = form.save(commit=False)
            req.requested_by = request.user
            req.save()
            messages.success(request, "Request sent to the librarian.")
            return redirect("catalogue:requests")
    reqs = BookRequest.objects.select_related("requested_by__profile")
    if not is_lib:
        reqs = reqs.filter(requested_by=request.user)
    return render(request, "catalogue/requests.html", {"form": form, "reqs": reqs, "is_lib": is_lib})


@librarian_required
@require_POST
def request_decide(request, pk):
    req = get_object_or_404(BookRequest, pk=pk)
    decision = request.POST.get("decision")
    if decision in (BookRequest.APPROVED, BookRequest.REJECTED):
        req.status = decision
        req.librarian_note = request.POST.get("note", "")[:250]
        req.save()
        from circulation.services import notify
        notify(req.requested_by, f"Book request {req.get_status_display().lower()}",
               f"'{req.title}': {req.librarian_note or req.get_status_display()}",
               "success" if decision == BookRequest.APPROVED else "warning")
        messages.success(request, f"Request {req.get_status_display().lower()}.")
    return redirect("catalogue:requests")


@librarian_required
def currencies(request):
    form = CurrencyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Currency added.")
        return redirect("catalogue:currencies")
    rows = Currency.objects.annotate(n=Count("books"))
    return render(request, "catalogue/currencies.html", {"form": form, "rows": rows})


def _reprice(currency):
    for book in currency.books.all():
        book.save(update_fields=["price_inr"])


@librarian_required
@require_POST
def currency_rate(request, pk):
    currency = get_object_or_404(Currency, pk=pk)
    try:
        rate = Decimal(request.POST.get("rate", ""))
        if rate <= 0:
            raise ValueError
    except (ArithmeticError, ValueError):
        messages.error(request, "Enter a rate above 0.")
        return redirect("catalogue:currencies")
    currency.rate_to_inr = rate
    currency.save()
    _reprice(currency)
    messages.success(request, f"1 {currency.code} = Rs. {rate}. Book prices updated.")
    return redirect("catalogue:currencies")


RATE_API = "https://open.er-api.com/v6/latest/INR"


@librarian_required
@require_POST
def currency_refresh(request):
    """Fetch today's rates from the internet. Falls back to saved rates if offline."""
    try:
        with urllib.request.urlopen(RATE_API, timeout=6) as resp:  # nosec B310 - fixed https URL
            rates = json.load(resp)["rates"]
    except Exception:  # noqa: BLE001 - any network failure keeps the saved rates
        messages.warning(request, "Could not reach the rate service. Saved rates are kept; you can edit them by hand.")
        return redirect("catalogue:currencies")
    updated = 0
    for currency in Currency.objects.exclude(code="INR"):
        per_inr = rates.get(currency.code)
        if per_inr:
            currency.rate_to_inr = (Decimal("1") / Decimal(str(per_inr))).quantize(Decimal("0.0001"))
            currency.save()
            _reprice(currency)
            updated += 1
    messages.success(request, f"Live rates loaded for {updated} currencies. Book prices updated.")
    return redirect("catalogue:currencies")


# ----- CSV import / export -----

SAMPLE_ROWS = [
    ["Software Architecture in Practice", "Len Bass", "4th", "DEPT", "Software Engineering", "ISE", "", "USD",
     "64.99", "3", "software-architecture.png", "Addison-Wesley", "9780136886099", "", "2021", "ISE-R2-S1", ""],
    ["Deep Learning", "Ian Goodfellow", "1st", "DEPT", "Machine Learning", "ISE", "", "USD", "80.00", "2",
     "deep-learning.png", "MIT Press", "9780262035613", "", "2016", "ISE-R4-S2", ""],
    ["GATE Mechanical Engineering 2027", "MADE EASY Team", "2027", "EXAM", "GATE Preparation", "", "GATE", "INR",
     "1095", "4", "gate-mechanical.png", "MADE EASY Publications", "", "", "2026", "EXAM-R1-S3", ""],
    ["Business Today", "India Today Group", "Fortnightly", "MAG", "Business", "", "", "INR", "100", "2",
     "business-today.png", "Living Media", "", "Dec 2026", "2026", "MAG-R1-S1", ""],
]


@librarian_required
def import_books_view(request):
    from .csvio import COLUMNS, import_books

    report = None
    if request.method == "POST":
        upload = request.FILES.get("csv_file")
        if not upload or not upload.name.lower().endswith(".csv"):
            messages.error(request, "Please choose a .csv file.")
        elif upload.size > 5 * 1024 * 1024:
            messages.error(request, "The CSV file is bigger than 5 MB.")
        else:
            dry = bool(request.POST.get("dry_run"))
            report = import_books(upload, request.FILES.getlist("images"), dry_run=dry)
            report["dry_run"] = dry
            if not report["errors"] and not dry:
                messages.success(request, f"Imported {report['created']} new and updated {report['updated']} books, "
                                          f"{report['copies']} RFID copies, {report['covers']} covers.")
    return render(request, "catalogue/import.html", {"columns": COLUMNS, "report": report})


@librarian_required
def sample_csv(request):
    from .csvio import COLUMNS, csv_response

    return csv_response("smartlib_books_sample", [c for c, _, _ in COLUMNS], SAMPLE_ROWS)


@librarian_required
def export_books(request):
    from .csvio import csv_response

    books = with_counts(Book.objects.select_related("department", "currency")).order_by("section", "title")
    rows = ([b.title, b.author, b.edition, b.volume, b.get_section_display(), b.department.code if b.department else "",
             b.subject, b.exam, b.publisher, b.isbn, b.year or "", b.shelf, b.currency.code, b.price_original,
             b.price_inr, b.total, b.avail] for b in books)
    header = ["Title", "Author", "Edition", "Volume", "Section", "Department", "Subject", "Exam", "Publisher",
              "ISBN/ISSN", "Year", "Shelf", "Currency", "Price", "Price (INR)", "Copies", "Available"]
    return csv_response("smartlib_catalogue", header, rows)
