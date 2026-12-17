from django.urls import path

from tablon import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
]
