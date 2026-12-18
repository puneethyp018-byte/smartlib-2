from django.contrib import admin

from .models import Loan, Notification


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("copy", "member", "issued_on", "due_on", "returned_on", "channel", "fine_amount")
    list_filter = ("channel",)


admin.site.register(Notification)
