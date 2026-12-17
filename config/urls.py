from django.http import HttpResponse
from django.urls import path


def inicio(request):
    return HttpResponse("Ciudad Viva · Tablón ciudadano", content_type="text/plain; charset=utf-8")


urlpatterns = [path("", inicio, name="inicio")]
