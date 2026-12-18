import json

from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from catalogue.models import Currency
from core.decorators import librarian_required

from .forms import ExpenseForm, FinancialYearForm, PurchaseForm
from .models import FinancialYear
from .services import FinanceError, record_purchase


@librarian_required
def overview(request):
    years = FinancialYear.objects.all()
    fy_id = request.GET.get("fy")
    year = get_object_or_404(FinancialYear, pk=fy_id) if fy_id else (FinancialYear.for_date() or years.first())
    context = {"years": years, "year": year}
    if year:
        purchases = year.purchases.select_related("book__department", "currency")
        by_dept = (
            purchases.values("book__department__code").annotate(spent=Sum("total_inr"), qty=Sum("quantity"))
            .order_by("-spent")
        )
        top = max((r["spent"] for r in by_dept), default=1) or 1
        context.update({
            "purchases": purchases[:20],
            "expenses": year.expenses.all()[:10],
            "by_dept": [dict(r, width=int(r["spent"] * 100 / top)) for r in by_dept],
            "imported_spent": purchases.exclude(currency__code="INR").aggregate(t=Sum("total_inr"))["t"] or 0,
        })
    return render(request, "finance/overview.html", context)


@librarian_required
def year_add(request):
    form = FinancialYearForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        year = form.save()
        messages.success(request, f"{year} added with budget Rs. {year.budget}.")
        return redirect(f"/finance/?fy={year.pk}")
    return render(request, "finance/form.html", {"form": form, "title": "Add financial year", "icon": "calendar"})


@librarian_required
def purchase_add(request):
    form = PurchaseForm(request.POST or None, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        try:
            p = record_purchase(user=request.user, **form.cleaned_data)
        except FinanceError as err:
            messages.error(request, str(err))
        else:
            messages.success(request, f"Purchase saved: Rs. {p.total_inr}. {p.quantity} RFID-tagged copies added to the shelf.")
            return redirect(f"/finance/?fy={p.financial_year_id}")
    rates = {c.pk: str(c.rate_to_inr) for c in Currency.objects.all()}
    return render(request, "finance/form.html", {
        "form": form, "title": "Record book purchase", "icon": "receipt", "rates_json": json.dumps(rates),
        "purchase": True,
    })


@librarian_required
def expense_add(request):
    form = ExpenseForm(request.POST or None, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        expense = form.save(commit=False)
        expense.financial_year = FinancialYear.for_date(expense.date)
        if expense.financial_year is None:
            messages.error(request, "No financial year covers that date. Add the year first.")
        else:
            expense.save()
            messages.success(request, "Expense saved.")
            return redirect(f"/finance/?fy={expense.financial_year_id}")
    return render(request, "finance/form.html", {"form": form, "title": "Record other expense", "icon": "wallet"})


@librarian_required
def export_purchases(request):
    from catalogue.csvio import csv_response

    year = get_object_or_404(FinancialYear, pk=request.GET.get("fy")) if request.GET.get("fy") else FinancialYear.for_date()
    purchases = year.purchases.select_related("book", "currency") if year else []
    rows = ([p.date.strftime("%d-%m-%Y"), p.invoice_no, p.vendor, p.book.title, p.book.edition, p.quantity,
             p.currency.code, p.unit_price, p.exchange_rate, p.total_inr] for p in purchases)
    header = ["Date", "Invoice", "Vendor", "Book", "Edition", "Qty", "Currency", "Unit price", "Rate to INR", "Total (INR)"]
    return csv_response(f"smartlib_purchases_FY{year.name if year else ''}", header, rows)


@librarian_required
def report_pdf(request):
    from django.http import HttpResponse

    from .report import build_report

    year = get_object_or_404(FinancialYear, pk=request.GET.get("fy")) if request.GET.get("fy") else FinancialYear.for_date()
    if year is None:
        messages.error(request, "Add a financial year first.")
        return redirect("finance:overview")
    pdf = build_report(year, request.user.profile.display_name)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="SmartLib_Report_FY{year.name}.pdf"'
    return response
