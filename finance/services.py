from django.db import transaction

from catalogue.models import BookCopy

from .models import FinancialYear, Purchase


class FinanceError(Exception):
    pass


@transaction.atomic
def record_purchase(*, date, vendor, invoice_no, book, quantity, currency, unit_price, user=None):
    """Save a purchase and add one RFID-tagged copy per book bought."""
    year = FinancialYear.for_date(date)
    if year is None:
        raise FinanceError(f"No financial year covers {date:%d %b %Y}. Add the year first.")
    purchase = Purchase.objects.create(
        financial_year=year,
        date=date,
        vendor=vendor,
        invoice_no=invoice_no,
        book=book,
        quantity=quantity,
        currency=currency,
        unit_price=unit_price,
        recorded_by=user,
    )
    for _ in range(quantity):
        BookCopy.objects.create(book=book, purchase=purchase, added_on=date)
    from circulation.services import offer_available_copies
    offer_available_copies(book)
    return purchase
