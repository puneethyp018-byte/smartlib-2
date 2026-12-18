from django.urls import path

from . import views

app_name = "catalogue"
urlpatterns = [
    path("", views.book_list, name="books"),
    path("shelves/", views.departments, name="departments"),
    path("add/", views.book_form, name="book_add"),
    path("import/", views.import_books_view, name="import"),
    path("import/sample.csv", views.sample_csv, name="sample_csv"),
    path("export.csv", views.export_books, name="export"),
    path("<int:pk>/", views.book_detail, name="book_detail"),
    path("<int:pk>/edit/", views.book_form, name="book_edit"),
    path("<int:pk>/copies/", views.copies_add, name="copies_add"),
    path("<int:pk>/recommend/", views.recommend, name="recommend"),
    path("<int:pk>/unrecommend/", views.unrecommend, name="unrecommend"),
    path("copy/<int:pk>/status/", views.copy_status, name="copy_status"),
    path("recommendations/", views.recommendations, name="recommendations"),
    path("requests/", views.book_requests, name="requests"),
    path("requests/<int:pk>/decide/", views.request_decide, name="request_decide"),
    path("currencies/", views.currencies, name="currencies"),
    path("currencies/<int:pk>/rate/", views.currency_rate, name="currency_rate"),
    path("currencies/refresh/", views.currency_refresh, name="currency_refresh"),
]
