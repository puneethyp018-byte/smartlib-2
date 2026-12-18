"""Members of the library: librarians, staff and students."""
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models


class Department(models.Model):
    """An academic department. Books are shelved department-wise."""

    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)
    block = models.CharField(max_length=40, blank=True, help_text="Library block / floor")

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.name


class Profile(models.Model):
    """Role and ID card details for every user."""

    LIBRARIAN = "LIBRARIAN"
    STAFF = "STAFF"
    STUDENT = "STUDENT"
    ROLE_CHOICES = [(LIBRARIAN, "Librarian"), (STAFF, "Staff"), (STUDENT, "Student")]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=STUDENT)
    member_id = models.CharField(
        max_length=20, unique=True, help_text="USN for students, Staff ID for staff"
    )
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="members"
    )
    phone = models.CharField(max_length=15, blank=True)
    semester = models.PositiveSmallIntegerField(null=True, blank=True)
    designation = models.CharField(max_length=60, blank=True)
    kiosk_pin = models.CharField(max_length=128, blank=True, help_text="Hashed 4-digit PIN for the kiosk")

    class Meta:
        ordering = ["role", "member_id"]

    def __str__(self):
        return f"{self.display_name} ({self.member_id})"

    def set_pin(self, pin):
        self.kiosk_pin = make_password(pin)

    def check_pin(self, pin):
        return bool(self.kiosk_pin) and check_password(pin or "", self.kiosk_pin)

    @property
    def has_pin(self):
        return bool(self.kiosk_pin)

    @property
    def display_name(self):
        return self.user.get_full_name() or self.user.username

    @property
    def initials(self):
        parts = self.display_name.split()
        return "".join(p[0] for p in parts[:2]).upper() or "U"

    @property
    def rules(self):
        return settings.LOAN_RULES[self.role]

    @property
    def loan_days(self):
        return self.rules["loan_days"]

    @property
    def max_books(self):
        return self.rules["max_books"]

    @property
    def fine_per_day(self):
        return self.rules["fine_per_day"]

    @property
    def id_label(self):
        return {"STUDENT": "USN", "STAFF": "Staff ID"}.get(self.role, "Employee ID")
