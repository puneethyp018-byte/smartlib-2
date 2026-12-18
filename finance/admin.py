from django.contrib import admin

from .models import Expense, FinancialYear, Purchase

admin.site.register(FinancialYear)
admin.site.register(Purchase)
admin.site.register(Expense)
