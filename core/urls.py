from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("alerts/", views.notifications, name="notifications"),
    path("alerts/read/", views.notifications_read, name="notifications_read"),
]
