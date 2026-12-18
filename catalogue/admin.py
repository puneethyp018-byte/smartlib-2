from django.contrib import admin

from .models import Book, BookCopy, BookRequest, Currency, Recommendation


class CopyInline(admin.TabularInline):
    model = BookCopy
    extra = 0


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("title", "edition", "section", "department", "currency", "price_original", "price_inr")
    list_filter = ("section", "department", "currency")
    search_fields = ("title", "author", "isbn")
    inlines = [CopyInline]


@admin.register(BookCopy)
class BookCopyAdmin(admin.ModelAdmin):
    list_display = ("accession_no", "rfid_tag", "book", "status")
    list_filter = ("status",)
    search_fields = ("accession_no", "rfid_tag", "book__title")


admin.site.register(Currency)
admin.site.register(Recommendation)
admin.site.register(BookRequest)
