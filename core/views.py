from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Count
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Department, Profile
from catalogue.models import Book, BookCopy, BookRequest, Recommendation
from catalogue.views import with_counts
from circulation.models import Loan
from circulation.services import generate_due_alerts, outstanding_fines
from digital.models import EResource
from finance.models import FinancialYear
from stockaudit.models import StockAudit

from .charts import donut, line_chart, sparkline
from .decorators import any_role_required


def home(request):
    if request.session.get("kiosk_mode"):
        return redirect("circulation:kiosk")
    return redirect("core:dashboard" if request.user.is_authenticated else "accounts:login")


@any_role_required
def dashboard(request):
    if request.user.profile.role == Profile.LIBRARIAN:
        return librarian_dashboard(request)
    return member_dashboard(request)


def _bar_series(values):
    top = max((v for _, v in values), default=0) or 1
    return [{"label": label, "value": v, "height": max(int(v * 100 / top), 3 if v else 0)} for label, v in values]


def librarian_dashboard(request):
    today = timezone.localdate()
    # Due alerts go out automatically once a day, the first time a librarian opens the dashboard.
    if cache.add(f"alerts-run-{today}", True, 60 * 60 * 24):
        generate_due_alerts()

    open_loans = Loan.objects.filter(returned_on__isnull=True)
    overdue = open_loans.filter(due_on__lt=today).select_related("copy__book", "member__profile").order_by("due_on")
    days = [today - timedelta(days=i) for i in range(29, -1, -1)]
    issued_series = [Loan.objects.filter(issued_on__date=d).count() for d in days]
    returned_series = [Loan.objects.filter(returned_on__date=d).count() for d in days]
    prev_30 = Loan.objects.filter(issued_on__date__gte=today - timedelta(days=59),
                                  issued_on__date__lt=today - timedelta(days=29)).count()
    trend = round((sum(issued_series) - prev_30) * 100 / prev_30) if prev_30 else 0
    section_colours = {"DEPT": "#1d4ed8", "MAG": "#7a5af8", "EXAM": "#f79009", "REF": "#53b1fd"}
    section_names = {"DEPT": "Department", "MAG": "Magazines", "EXAM": "Exam prep", "REF": "Reference"}
    by_section = (BookCopy.objects.exclude(status=BookCopy.WITHDRAWN).values("book__section")
                  .annotate(n=Count("id")).order_by("-n"))
    collection = donut([(section_names[r["book__section"]], r["n"], section_colours[r["book__section"]])
                        for r in by_section])
    week = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        week.append((day.strftime("%a"), Loan.objects.filter(issued_on__date=day).count()))
    returns_week = Loan.objects.filter(returned_on__date__gte=today - timedelta(days=6)).count()
    depts = Department.objects.annotate(n=Count("books__copies")).order_by("-n")
    unpaid = Loan.objects.filter(returned_on__isnull=False, fine_amount__gt=0, fine_paid_on__isnull=True)
    kiosk_today = Loan.objects.filter(issued_on__date=today, channel=Loan.KIOSK).count()

    stats = {
        "titles": Book.objects.count(),
        "copies": BookCopy.objects.exclude(status=BookCopy.WITHDRAWN).count(),
        "issued": open_loans.count(),
        "overdue": overdue.count(),
        "students": Profile.objects.filter(role=Profile.STUDENT).count(),
        "staff": Profile.objects.filter(role=Profile.STAFF).count(),
        "fines": sum(x.fine_amount for x in unpaid) + sum(x.current_fine for x in overdue),
        "issued_today": Loan.objects.filter(issued_on__date=today).count(),
        "returned_today": Loan.objects.filter(returned_on__date=today).count(),
        "kiosk_today": kiosk_today,
        "missing": BookCopy.objects.filter(status=BookCopy.MISSING).count(),
        "eresources": EResource.objects.count(),
    }
    hour = timezone.localtime().hour
    return render(request, "core/dash_librarian.html", {
        "greeting": "morning" if hour < 12 else "afternoon" if hour < 17 else "evening",
        "stats": stats,
        "overdue": overdue[:6],
        "week": _bar_series(week),
        "line": line_chart([d.strftime("%d %b") for d in days], [issued_series, returned_series]),
        "issued_30": sum(issued_series), "returned_30": sum(returned_series), "trend": trend,
        "collection": collection,
        "spark_issued": sparkline(issued_series[-14:]),
        "spark_returned": sparkline(returned_series[-14:]),
        "avail_pct": round(BookCopy.objects.filter(status=BookCopy.AVAILABLE).count() * 100 / max(stats["copies"], 1)),
        "overdue_pct": round(stats["overdue"] * 100 / max(stats["issued"], 1)),
        "week_total": sum(v for _, v in week),
        "returns_week": returns_week,
        "depts": _bar_series([(d.code, d.n) for d in depts[:7]]),
        "fy": FinancialYear.for_date(),
        "pending_requests": BookRequest.objects.filter(status=BookRequest.PENDING).count(),
        "open_audit": StockAudit.objects.filter(status=StockAudit.OPEN).first(),
        "recent": Loan.objects.select_related("copy__book", "member__profile")[:7],
        "sections": Book.objects.values("section").annotate(n=Count("id")).order_by("section"),
    })


def member_dashboard(request):
    user = request.user
    profile = user.profile
    generate_due_alerts(users=[user])
    active = user.loans.filter(returned_on__isnull=True).select_related("copy__book").order_by("due_on")
    dept_books = Book.objects.filter(department=profile.department) if profile.department else Book.objects.all()
    popular = (
        with_counts(dept_books).annotate(loan_count=Count("copies__loans", distinct=True))
        .order_by("-loan_count", "title")[:5]
    )
    picks = Recommendation.objects.select_related("book", "staff__profile")
    if profile.department:
        picks = picks.filter(book__department=profile.department)
    context = {
        "active": active,
        "owed": outstanding_fines(user),
        "borrowed_total": user.loans.count(),
        "popular": popular,
        "picks": picks[:4],
        "new_books": with_counts(Book.objects.all()).order_by("-created_on")[:6],
        "alerts": user.notifications.filter(is_read=False)[:4],
        "eres": EResource.objects.order_by("-views")[:4],
        "exam_count": Book.objects.filter(section=Book.EXAM).count(),
        "mag_count": Book.objects.filter(section=Book.MAGAZINE).count(),
    }
    if profile.role == Profile.STAFF:
        context["my_recs"] = user.recommendations.count()
        context["my_requests"] = user.book_requests.all()[:4]
    return render(request, "core/dash_member.html", context)


@login_required
def notifications(request):
    notes = request.user.notifications.all()[:60]
    response = render(request, "core/notifications.html", {"notes": notes})
    return response


@login_required
@require_POST
def notifications_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    messages.success(request, "All alerts marked as read.")
    return redirect("core:notifications")
