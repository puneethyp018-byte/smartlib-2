"""Digital library: e-books, e-journals and online databases."""
from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import Department
from catalogue.models import Book


class EResource(models.Model):
    EBOOK = "EBOOK"
    EJOURNAL = "EJOURNAL"
    DATABASE = "DATABASE"
    VIDEO = "VIDEO"
    KIND_CHOICES = [
        (EBOOK, "E-book"),
        (EJOURNAL, "E-journal"),
        (DATABASE, "Database / portal"),
        (VIDEO, "Video lectures"),
    ]
    OPEN = "OPEN"
    CAMPUS = "CAMPUS"
    ACCESS_CHOICES = [(OPEN, "Open access"), (CAMPUS, "Campus network only")]

    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=8, choices=KIND_CHOICES, default=EBOOK)
    publisher = models.CharField(max_length=120, blank=True)
    subject = models.CharField(max_length=100)
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="eresources"
    )
    book = models.ForeignKey(
        Book, null=True, blank=True, on_delete=models.SET_NULL, related_name="ebooks",
        help_text="Link an e-book to its printed book",
    )
    url = models.URLField(blank=True)
    file = models.FileField(upload_to="eresources/", blank=True)
    identifier = models.CharField("ISBN / ISSN", max_length=20, blank=True)
    access = models.CharField(max_length=6, choices=ACCESS_CHOICES, default=OPEN)
    description = models.TextField(blank=True)
    views = models.PositiveIntegerField(default=0)
    added_on = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "title"]

    def __str__(self):
        return self.title

    def clean(self):
        if not self.url and not self.file:
            raise ValidationError("Give a link or upload a file.")
