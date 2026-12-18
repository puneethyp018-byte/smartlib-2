from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalogue.models import BookCopy
from core.testutils import make_book, make_member

from .models import Loan, Notification
from .services import CirculationError, collect_fine, generate_due_alerts, issue_book, renew_loan, return_book


class IssueReturnTests(TestCase):
    def setUp(self):
        self.student = make_member()
        self.staff = make_member("STF901", role="STAFF")
        self.book = make_book(copies=2)
        self.copy = self.book.copies.first()

    def test_issue_sets_due_date_by_role(self):
        loan = issue_book(self.student, self.copy)
        self.assertEqual(loan.due_on, timezone.localdate() + timedelta(days=14))
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.status, BookCopy.ISSUED)
        staff_loan = issue_book(self.staff, self.book.copies.last())
        self.assertEqual(staff_loan.due_on, timezone.localdate() + timedelta(days=30))

    def test_cannot_issue_same_copy_twice(self):
        issue_book(self.student, self.copy)
        with self.assertRaises(CirculationError):
            issue_book(self.staff, self.copy)

    def test_book_limit(self):
        book = make_book("Another", copies=5)
        for copy in book.copies.all()[:4]:
            issue_book(self.student, copy)
        with self.assertRaisesMessage(CirculationError, "Limit reached"):
            issue_book(self.student, book.copies.all()[4])

    def test_reference_books_not_issued(self):
        ref = make_book("Dictionary", section="REF")
        with self.assertRaises(CirculationError):
            issue_book(self.student, ref.copies.first())

    def test_late_return_fine_is_days_times_rate(self):
        loan = issue_book(self.student, self.copy)
        Loan.objects.filter(pk=loan.pk).update(due_on=timezone.localdate() - timedelta(days=5))
        loan = return_book(self.copy)
        self.assertEqual(loan.fine_amount, Decimal("10.00"))  # 5 days x Rs. 2
        collect_fine(loan)
        self.assertIsNotNone(loan.fine_paid_on)

    def test_overdue_member_blocked(self):
        loan = issue_book(self.student, self.copy)
        Loan.objects.filter(pk=loan.pk).update(due_on=timezone.localdate() - timedelta(days=1))
        with self.assertRaisesMessage(CirculationError, "overdue"):
            issue_book(self.student, self.book.copies.last())

    def test_renew_once(self):
        loan = issue_book(self.student, self.copy)
        old = loan.due_on
        renew_loan(loan)
        self.assertEqual(loan.due_on, old + timedelta(days=14))
        with self.assertRaises(CirculationError):
            renew_loan(loan)

    def test_due_alerts_sent_once(self):
        loan = issue_book(self.student, self.copy)
        Loan.objects.filter(pk=loan.pk).update(due_on=timezone.localdate() + timedelta(days=1))
        self.assertEqual(generate_due_alerts(), 1)
        self.assertEqual(generate_due_alerts(), 0)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Due soon").exists())


class KioskTests(TestCase):
    def setUp(self):
        self.librarian = make_member("LIB901", role="LIBRARIAN")
        self.student = make_member()
        self.student.profile.set_pin("4826")
        self.student.profile.save()
        self.book = make_book(copies=1)
        self.copy = self.book.copies.first()
        from django.core.cache import cache
        cache.clear()

    def sign_in_at_kiosk(self, pin="4826"):
        url = reverse("circulation:kiosk")
        self.client.post(url, {"action": "card", "code": "1ks23is901"})
        self.client.post(url, {"action": "pin", "pin": pin})

    def open_kiosk(self):
        self.client.login(username="LIB901", password="Pass@12345")
        self.client.post(reverse("circulation:kiosk_launch"))

    def test_kiosk_needs_librarian_to_open(self):
        self.assertEqual(self.client.get(reverse("circulation:kiosk")).status_code, 403)

    def test_launch_signs_librarian_out(self):
        self.open_kiosk()
        self.assertEqual(self.client.get(reverse("circulation:desk")).status_code, 302)

    def test_scan_card_then_book_issues_then_returns(self):
        self.open_kiosk()
        url = reverse("circulation:kiosk")
        self.sign_in_at_kiosk()
        self.client.post(url, {"action": "book", "code": self.copy.rfid_tag})
        loan = Loan.objects.get()
        self.assertEqual(loan.channel, Loan.KIOSK)
        self.assertTrue(loan.is_open)
        self.client.post(url, {"action": "book", "code": self.copy.rfid_tag})
        loan.refresh_from_db()
        self.assertFalse(loan.is_open)

    def test_refresh_does_not_repeat_action(self):
        self.open_kiosk()
        url = reverse("circulation:kiosk")
        self.sign_in_at_kiosk()
        response = self.client.post(url, {"action": "book", "code": self.copy.rfid_tag})
        self.assertEqual(response.status_code, 302)
        self.client.get(url)
        self.assertEqual(Loan.objects.filter(returned_on__isnull=True).count(), 1)

    def test_book_scan_without_card_does_nothing(self):
        self.open_kiosk()
        self.client.post(reverse("circulation:kiosk"), {"action": "book", "code": self.copy.rfid_tag})
        self.assertFalse(Loan.objects.exists())


class KioskPinTests(KioskTests):
    def test_wrong_pin_blocks_books(self):
        self.open_kiosk()
        self.sign_in_at_kiosk(pin="0000")
        self.client.post(reverse("circulation:kiosk"), {"action": "book", "code": self.copy.rfid_tag})
        self.assertFalse(Loan.objects.exists())

    def test_three_wrong_pins_lock_card(self):
        self.open_kiosk()
        url = reverse("circulation:kiosk")
        self.client.post(url, {"action": "card", "code": "1KS23IS901"})
        for _ in range(3):
            self.client.post(url, {"action": "pin", "pin": "1111"})
        self.client.post(url, {"action": "card", "code": "1KS23IS901"})
        self.client.post(url, {"action": "pin", "pin": "4826"})  # right PIN, but locked
        self.client.post(url, {"action": "book", "code": self.copy.rfid_tag})
        self.assertFalse(Loan.objects.exists())

    def test_card_without_pin_refused(self):
        make_member("1KS23IS902")
        self.open_kiosk()
        self.client.post(reverse("circulation:kiosk"), {"action": "card", "code": "1KS23IS902"})
        page = self.client.get(reverse("circulation:kiosk"))
        self.assertContains(page, "No kiosk PIN set")


class ReservationTests(TestCase):
    def setUp(self):
        from .services import issue_book
        self.a = make_member("1KS23IS801")
        self.b = make_member("1KS23IS802")
        self.c = make_member("1KS23IS803")
        self.book = make_book(copies=1)
        self.copy = self.book.copies.get()
        issue_book(self.a, self.copy)

    def test_cannot_reserve_when_copy_on_shelf(self):
        from .services import reserve_book
        other = make_book("Free book", copies=1)
        with self.assertRaises(CirculationError):
            reserve_book(self.b, other)

    def test_return_holds_copy_for_first_in_queue(self):
        from .models import Reservation
        from .services import issue_book, reserve_book
        first = reserve_book(self.b, self.book)
        reserve_book(self.c, self.book)
        return_book(self.copy)
        self.copy.refresh_from_db()
        first.refresh_from_db()
        self.assertEqual(self.copy.status, BookCopy.ON_HOLD)
        self.assertEqual(first.status, Reservation.READY)
        with self.assertRaisesMessage(CirculationError, "kept for another member"):
            issue_book(self.c, self.copy)
        issue_book(self.b, self.copy)
        first.refresh_from_db()
        self.assertEqual(first.status, Reservation.COLLECTED)

    def test_expired_hold_moves_to_next_member(self):
        from .models import Reservation
        from .services import expire_holds, reserve_book
        first = reserve_book(self.b, self.book)
        second = reserve_book(self.c, self.book)
        return_book(self.copy)
        Reservation.objects.filter(pk=first.pk).update(hold_until=timezone.localdate() - timedelta(days=1))
        expire_holds()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, Reservation.EXPIRED)
        self.assertEqual(second.status, Reservation.READY)

    def test_cancel_ready_hold_frees_copy(self):
        from .services import cancel_reservation, reserve_book
        res = reserve_book(self.b, self.book)
        return_book(self.copy)
        res.refresh_from_db()
        cancel_reservation(res)
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.status, BookCopy.AVAILABLE)
