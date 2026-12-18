from django.contrib import admin

from .models import EResource


@admin.register(EResource)
class EResourceAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "subject", "access", "views")
    list_filter = ("kind", "access")
