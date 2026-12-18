from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from core.testutils import make_book, make_member

from .models import BookCopy, Currency


class CurrencyTests(TestCase):
    def test_imported_price_converted_to_inr(self):
        book = make_book(currency="USD", rate="84.50", price="100")
        self.assertEqual(book.price_inr, Decimal("8450.00"))
        self.assertTrue(book.is_imported)

    def test_rate_change_reprices_books(self):
        book = make_book(currency="USD", rate="80", price="10")
        lib = make_member("LIB901", role="LIBRARIAN")
        self.client.force_login(lib)
        usd = Currency.objects.get(code="USD")
        self.client.post(reverse("catalogue:currency_rate", args=[usd.pk]), {"rate": "90"})
        book.refresh_from_db()
        self.assertEqual(book.price_inr, Decimal("900.00"))


class CopyTests(TestCase):
    def test_each_copy_gets_unique_rfid_and_accession(self):
        book = make_book(copies=3)
        tags = set(book.copies.values_list("rfid_tag", flat=True))
        accs = set(book.copies.values_list("accession_no", flat=True))
        self.assertEqual(len(tags), 3)
        self.assertEqual(len(accs), 3)
        self.assertTrue(all(t.startswith("E280") for t in tags))

    def test_available_count(self):
        book = make_book(copies=3)
        BookCopy.objects.filter(pk=book.copies.first().pk).update(status=BookCopy.ISSUED)
        self.assertEqual(book.available_count, 2)
        self.assertEqual(book.total_count, 3)


class AccessTests(TestCase):
    def test_roles_see_only_their_pages(self):
        student = make_member()
        self.client.force_login(student)
        self.assertEqual(self.client.get(reverse("catalogue:books")).status_code, 200)
        self.assertEqual(self.client.get(reverse("catalogue:book_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("circulation:desk")).status_code, 403)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("catalogue:books"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)


class CsvImportTests(TestCase):
    HEADER = "title,author,edition,section,subject,department,exam,currency,price,copies,cover_image\n"

    def setUp(self):
        import io
        import tempfile

        from django.test import override_settings
        from PIL import Image

        self.media = override_settings(MEDIA_ROOT=tempfile.mkdtemp())
        self.media.enable()
        self.addCleanup(self.media.disable)
        make_book(copies=0)  # creates ISE department and INR currency
        Currency.objects.create(code="USD", name="Dollar", symbol="$", rate_to_inr=Decimal("80"))
        self.client.force_login(make_member("LIB901", role="LIBRARIAN"))
        buf = io.BytesIO()
        Image.new("RGB", (20, 30), "navy").save(buf, "PNG")
        self.png = buf.getvalue()

    def upload(self, rows, dry=False, images=()):
        from django.core.files.uploadedfile import SimpleUploadedFile

        data = {"csv_file": SimpleUploadedFile("books.csv", (self.HEADER + rows).encode()),
                "images": [SimpleUploadedFile(n, b) for n, b in images]}
        if dry:
            data["dry_run"] = "1"
        return self.client.post(reverse("catalogue:import"), data)

    def test_import_creates_books_copies_and_cover(self):
        from .models import Book

        self.upload("Deep Learning,Goodfellow,1st,DEPT,Machine Learning,ISE,,USD,80,3,dl.png\n",
                    images=[("dl.png", self.png)])
        book = Book.objects.get(title="Deep Learning")
        self.assertEqual(book.copies.count(), 3)
        self.assertEqual(book.price_inr, Decimal("6400.00"))
        self.assertTrue(book.cover.name.startswith("covers/"))

    def test_bad_row_imports_nothing(self):
        from .models import Book

        before = Book.objects.count()
        r = self.upload("Good,A,1st,DEPT,X,ISE,,INR,10,1,\nBad,B,1st,DEPT,X,NOPE,,INR,abc,1,\n")
        self.assertContains(r, "Row 3")
        self.assertEqual(Book.objects.count(), before)

    def test_dry_run_saves_nothing(self):
        from .models import Book

        before = Book.objects.count()
        self.upload("Good,A,1st,MAG,X,,,INR,10,1,\n", dry=True)
        self.assertEqual(Book.objects.count(), before)

    def test_export_blocks_formula_injection(self):
        make_book(title="=HYPERLINK(\"http://x\")", copies=1)
        body = self.client.get(reverse("catalogue:export")).content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", body)

    def test_students_cannot_import(self):
        self.client.force_login(make_member("1KS23IS777"))
        self.assertEqual(self.client.get(reverse("catalogue:import")).status_code, 403)
