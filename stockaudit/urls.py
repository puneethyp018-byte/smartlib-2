from django.urls import path

from . import views

app_name = "stockaudit"
urlpatterns = [
    path("", views.audit_list, name="list"),
    path("start/", views.audit_start, name="start"),
    path("<int:pk>/", views.audit_detail, name="detail"),
    path("<int:pk>/close/", views.audit_close, name="close"),
]
