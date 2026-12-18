"""Small helpers shared by the tests."""
from decimal import Decimal

from django.contrib.auth import get_user_model

from accounts.models import Department, Profile
from catalogue.models import Book, BookCopy, Currency


def make_member(member_id="1KS23IS901", role="STUDENT", password="Pass@12345", dept=None):
    dept = dept or Department.objects.get_or_create(code="ISE", defaults={"name": "Information Science"})[0]
    user = get_user_model().objects.create_user(username=member_id, password=password, first_name="Test")
    Profile.objects.create(user=user, role=role, member_id=member_id, department=dept)
    return user


def make_book(title="Test Book", copies=1, currency="INR", rate="1", price="500", section="DEPT", **kw):
    cur, _ = Currency.objects.get_or_create(code=currency, defaults={"name": currency, "symbol": "$", "rate_to_inr": Decimal(rate)})
    dept = Department.objects.get_or_create(code="ISE", defaults={"name": "Information Science"})[0]
    book = Book.objects.create(title=title, author="Author", subject="Software Engineering", section=section,
                               department=dept, currency=cur, price_original=Decimal(price), **kw)
    for _ in range(copies):
        BookCopy.objects.create(book=book)
    return book
