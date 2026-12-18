from django.test import TestCase

from catalogue.models import BookCopy
from core.testutils import make_book

from .models import StockAudit
from .services import AuditError, close_audit, scan_copy


class StockAuditTests(TestCase):
    def test_unscanned_shelf_copies_become_missing(self):
        book = make_book(copies=3)
        a, b, c = book.copies.all()
        BookCopy.objects.filter(pk=c.pk).update(status=BookCopy.ISSUED)
        audit = StockAudit.objects.create(academic_year="2026-27")
        scan_copy(audit, a)
        close_audit(audit)
        b.refresh_from_db()
        self.assertEqual(b.status, BookCopy.MISSING)
        self.assertEqual((audit.found_count, audit.missing_count, audit.on_loan_count, audit.expected_count), (1, 1, 1, 2))
        with self.assertRaises(AuditError):
            scan_copy(audit, a)

    def test_missing_book_found_again(self):
        book = make_book(copies=1)
        copy = book.copies.get()
        BookCopy.objects.filter(pk=copy.pk).update(status=BookCopy.MISSING)
        copy.refresh_from_db()
        scan_copy(StockAudit.objects.create(academic_year="2027-28"), copy)
        copy.refresh_from_db()
        self.assertEqual(copy.status, BookCopy.AVAILABLE)
