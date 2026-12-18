from django.contrib import admin

from .models import Department, Profile


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "block")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("member_id", "user", "role", "department")
    list_filter = ("role", "department")
    search_fields = ("member_id", "user__first_name", "user__last_name")
