"""Vistas del tablón. Django valida las peticiones antes de tocar la nube."""
import logging
import re
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.timesince import timesince
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from . import archivos, repositorio
from .dominio import ESTADOS, TIPOS
from .forms import HiloForm

log = logging.getLogger(__name__)
def _listar():
    # Un solo proceso en Render. Compartir la lectura entre visitantes evita
    # volver a facturar toda la colección cada vez que se actualiza un contador.
    if settings.MODO_DEMO:
        return repositorio.listar()
    return cache.get_or_set("hilos", repositorio.listar, timeout=30)


def _tarjeta(hilo):
    hilo["tipo_texto"] = dict(TIPOS)[hilo["tipo"]]
    hilo["estado_texto"] = dict(ESTADOS)[hilo["estado"]]
    hilo["foto"] = next((a for a in hilo["adjuntos"] if a["tipo_media"] == "imagen"), None)
    hace = timesince(hilo["creado_en"], depth=1)
    hilo["antiguedad"] = "Ahora" if hace.startswith("0") else f"Hace {hace}"
    return hilo


@require_GET
@never_cache
def inicio(request):
    return render(request, "inicio.html", {"hilos": [_tarjeta(h) for h in _listar()]})


def _escribir(form, id):
    """Compensa las subidas si el documento no llega a guardarse."""
    datos = form.cleaned_data
    adjuntos = []
    try:
        adjuntos = archivos.subir(id, datos["adjuntos"])
        repositorio.crear(id, datos, adjuntos)
    except Exception:
        log.exception("Error al publicar en el hilo %s.", id)
        archivos.eliminar(adjuntos)
        form.add_error(None, "No se pudo publicar. Vuelve a seleccionar los archivos e inténtalo de nuevo.")
        return False
    cache.delete("hilos")
    return True


@require_http_methods(["GET", "POST"])
def publicar(request):
    form = HiloForm(request.POST, request.FILES) if request.method == "POST" else HiloForm()
    if form.is_valid():
        id = uuid4().hex
        if _escribir(form, id):
            messages.success(request, "¡Tu hilo ya está en el tablón!")
            return redirect("detalle", id=id)
    return render(request, "publicar.html", {"form": form})


def _hilo(id):
    hilo = repositorio.obtener(id)
    if not hilo:
        raise Http404("El hilo no existe.")
    return _tarjeta(hilo)


@require_GET
def detalle(request, id):
    return render(request, "detalle.html", {"hilo": _hilo(id)})


@require_GET
def media_demo(request, id, nombre):
    # No exponemos la carpeta JSON ni permitimos navegar por rutas arbitrarias.
    if not settings.MODO_DEMO or not re.fullmatch(r"[a-z0-9_-]+[.][a-z0-9]+", nombre):
        raise Http404
    ruta = settings.DEMO_DIR / "media" / "hilos" / id / nombre
    ext = Path(nombre).suffix[1:]
    if ext not in archivos.FORMATOS or not ruta.is_file():
        raise Http404
    tipo, mime = archivos.FORMATOS[ext]
    return FileResponse(ruta.open("rb"), content_type=mime, as_attachment=tipo == "documento",
                        filename=nombre.partition("_")[2])
