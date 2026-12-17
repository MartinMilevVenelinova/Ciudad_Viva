from django.urls import path

from tablon import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("publicar/", views.publicar, name="publicar"),
    path("hilo/<slug:id>/", views.detalle, name="detalle"),
    # La vista comprueba MODO_DEMO en cada petición y devuelve 404 en la nube.
    path("media/hilos/<slug:id>/<str:nombre>", views.media_demo),
]
