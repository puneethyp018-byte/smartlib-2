from datetime import date
from decimal import Decimal

from django.test import TestCase

from catalogue.models import Currency
from core.testutils import make_book

from .models import Expense, FinancialYear
from .services import FinanceError, record_purchase


class FinanceTests(TestCase):
    def setUp(self):
        self.fy = FinancialYear.objects.create(name="2026-27", start_date=date(2026, 4, 1),
                                               end_date=date(2027, 3, 31), budget=Decimal("100000"))
        self.book = make_book(copies=0, currency="USD", rate="80", price="50")

    def test_purchase_adds_copies_and_updates_balance(self):
        usd = Currency.objects.get(code="USD")
        p = record_purchase(date=date(2026, 7, 1), vendor="V", invoice_no="1", book=self.book,
                            quantity=4, currency=usd, unit_price=Decimal("50"))
        self.assertEqual(p.total_inr, Decimal("16000.00"))
        self.assertEqual(self.book.copies.count(), 4)
        Expense.objects.create(financial_year=self.fy, title="Labels", amount_inr=Decimal("4000"))
        self.assertEqual(self.fy.books_bought, 4)
        self.assertEqual(self.fy.total_spent, Decimal("20000.00"))
        self.assertEqual(self.fy.balance, Decimal("80000.00"))

    def test_old_purchase_keeps_old_rate(self):
        usd = Currency.objects.get(code="USD")
        p = record_purchase(date=date(2026, 7, 1), vendor="V", invoice_no="1", book=self.book,
                            quantity=1, currency=usd, unit_price=Decimal("50"))
        usd.rate_to_inr = Decimal("90")
        usd.save()
        p.refresh_from_db()
        self.assertEqual(p.total_inr, Decimal("4000.00"))

    def test_purchase_outside_any_year_fails(self):
        with self.assertRaises(FinanceError):
            record_purchase(date=date(2020, 1, 1), vendor="V", invoice_no="1", book=self.book,
                            quantity=1, currency=Currency.objects.get(code="USD"), unit_price=Decimal("1"))


class ReportTests(TestCase):
    def test_pdf_report_downloads(self):
        from django.urls import reverse

        from core.testutils import make_member
        FinancialYear.objects.create(name="2026-27", start_date=date(2026, 4, 1), end_date=date(2027, 3, 31),
                                     budget=Decimal("1000"))
        self.client.force_login(make_member("LIB901", role="LIBRARIAN"))
        r = self.client.get(reverse("finance:report"))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
