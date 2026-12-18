from django.urls import path

from . import views

app_name = "digital"
urlpatterns = [
    path("", views.library, name="library"),
    path("add/", views.add, name="add"),
    path("<int:pk>/open/", views.open_resource, name="open"),
]
