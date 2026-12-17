from django.urls import path

from tablon import spark, views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("guardados/", views.inicio, {"solo_guardados": True}, name="guardados"),
    path("publicar/", views.publicar, name="publicar"),
    path("contadores/", views.contadores, name="contadores"),
    path("hilo/<slug:id>/", views.detalle, name="detalle"),
    path("hilo/<slug:id>/responder/", views.responder, name="responder"),
    path("hilo/<slug:id>/estado/", views.cambiar_estado, name="cambiar_estado"),
    path("hilo/<slug:id>/guardar/", views.guardar, name="guardar"),
    # La vista comprueba MODO_DEMO en cada petición y devuelve 404 en la nube.
    path("media/hilos/<slug:id>/<str:nombre>", views.media_demo),
    path("adjuntos/<slug:id>/<str:nombre>", spark.descargar, name="adjunto_spark"),
]
