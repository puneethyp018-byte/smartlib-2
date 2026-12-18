from django.urls import path

from . import views

app_name = "circulation"
urlpatterns = [
    path("desk/", views.desk, name="desk"),
    path("loans/", views.loan_list, name="loans"),
    path("loans/export.csv", views.export_loans, name="export"),
    path("my-books/", views.my_loans, name="my_loans"),
    path("loans/<int:pk>/renew/", views.renew, name="renew"),
    path("fines/", views.fines, name="fines"),
    path("reserve/<int:book_id>/", views.reserve, name="reserve"),
    path("reservations/", views.reservations, name="reservations"),
    path("reservations/<int:pk>/cancel/", views.reservation_cancel, name="reservation_cancel"),
    path("fines/<int:pk>/collect/", views.fine_collect, name="fine_collect"),
    path("alerts/run/", views.run_alerts, name="run_alerts"),
    path("kiosk/", views.kiosk, name="kiosk"),
    path("kiosk/launch/", views.kiosk_launch, name="kiosk_launch"),
    path("kiosk/exit/", views.kiosk_exit, name="kiosk_exit"),
]
