from django.urls import path

from . import views

app_name = "finance"
urlpatterns = [
    path("", views.overview, name="overview"),
    path("report.pdf", views.report_pdf, name="report"),
    path("purchases/export.csv", views.export_purchases, name="export"),
    path("years/add/", views.year_add, name="year_add"),
    path("purchases/add/", views.purchase_add, name="purchase_add"),
    path("expenses/add/", views.expense_add, name="expense_add"),
]
