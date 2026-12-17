"""Vistas del tablón. Django valida las peticiones antes de tocar la nube."""
import logging
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.utils.timesince import timesince
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from . import archivos, repositorio
from .dominio import ESTADOS, SIGUIENTE, TIPOS
from .forms import EstadoForm, HiloForm, RespuestaForm

log = logging.getLogger(__name__)
ACCIONES = {"progreso": "Marcar en progreso", "solucionado": "Marcar como solucionado",
            "abierto": "Reabrir hilo"}


def _guardados(request):
    return request.get_signed_cookie("favoritos", default="").split()


def contexto(request):
    return {"guardados": _guardados(request), "demo": settings.MODO_DEMO}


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


def _resultados(request, solo_guardados):
    filtros = request.GET
    guardados = _guardados(request)
    palabras = slugify(filtros.get("q", "")[:150]).split("-")
    hilos = []
    for hilo in _listar():
        if solo_guardados and hilo["id"] not in guardados:
            continue
        if filtros.get("tematica") and filtros["tematica"] != hilo["tematica_id"]:
            continue
        if filtros.get("tipo") and filtros["tipo"] != hilo["tipo"]:
            continue
        texto = " ".join(hilo[k] for k in ("titulo", "barrio", "descripcion", "autor", "tematica_nombre"))
        indice = slugify(texto)
        if all(palabra in indice for palabra in palabras):
            hilos.append(hilo)

    # Los cuatro contadores se calculan antes del filtro de estado para que
    # se pueda saltar entre ellos manteniendo la búsqueda y la clasificación.
    cifras = Counter(h["estado"] for h in hilos)
    version = sha256("".join(f"{h['id']}{h['actualizado_en']}" for h in hilos).encode()).hexdigest()[:16]
    contadores = {"total": len(hilos), **{k: cifras[k] for k, _ in ESTADOS}, "version": version}
    if filtros.get("estado"):
        hilos = [h for h in hilos if h["estado"] == filtros["estado"]]
    if filtros.get("orden") == "antiguos":
        hilos.reverse()
    elif filtros.get("orden") == "respuestas":
        hilos.sort(key=lambda h: h["total_respuestas"], reverse=True)
    return hilos, contadores


@require_GET
@never_cache
def inicio(request, solo_guardados=False):
    try:
        hilos, cifras = _resultados(request, solo_guardados)
        temas = repositorio.tematicas()
    except Exception:
        log.exception("No se pudo leer el tablón.")
        return render(request, "sin_servicio.html", status=503)
    return render(request, "inicio.html", {
        "hilos": [_tarjeta(h) for h in hilos], "cifras": cifras,
        "temas": temas, "tipos": TIPOS, "solo_guardados": solo_guardados,
        "f": request.GET, "filtrando": any(request.GET.get(k) for k in ("estado", "tipo", "tematica", "q")),
    })


@require_GET
@never_cache
def contadores(request):
    try:
        _, cifras = _resultados(request, request.GET.get("guardados") == "1")
    except Exception:
        log.exception("No se pudieron leer los contadores.")
        return JsonResponse({"error": "Sin conexión con los datos"}, status=503)
    return JsonResponse(cifras)


def _escribir(form, id, *, respuesta=False):
    """Compensa las subidas si el documento no llega a guardarse."""
    datos = form.cleaned_data
    adjuntos = []
    try:
        adjuntos = archivos.subir(id, datos["adjuntos"])
        if respuesta:
            repositorio.responder(id, datos["autor"], datos["mensaje"], adjuntos)
        else:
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


def _detalle(request, hilo, respuesta=None, estado=None):
    siguiente = SIGUIENTE[hilo["estado"]]
    return render(request, "detalle.html", {
        "hilo": hilo, "respuestas": repositorio.respuestas(hilo["id"]),
        "form": respuesta or RespuestaForm(),
        "cambio": estado or EstadoForm(initial={"estado": siguiente}, auto_id="estado_%s"),
        "siguiente": siguiente, "accion": ACCIONES[siguiente],
    })


@require_GET
def detalle(request, id):
    return _detalle(request, _hilo(id))


@require_POST
def responder(request, id):
    hilo = _hilo(id)
    form = RespuestaForm(request.POST, request.FILES)
    if form.is_valid() and _escribir(form, id, respuesta=True):
        messages.success(request, "Tu respuesta se ha publicado.")
        return redirect(reverse("detalle", args=[id]) + "#conversacion")
    return _detalle(request, hilo, respuesta=form)


@require_POST
def cambiar_estado(request, id):
    hilo = _hilo(id)
    form = EstadoForm(request.POST, auto_id="estado_%s")
    if form.is_valid():
        try:
            repositorio.cambiar_estado(id, **form.cleaned_data)
        except ValueError:
            form.add_error(None, "El estado ha cambiado. Recarga el hilo para continuar.")
        except Exception:
            log.exception("No se pudo actualizar el estado del hilo %s.", id)
            form.add_error(None, "No se pudo cambiar el estado. Inténtalo de nuevo.")
        else:
            cache.delete("hilos")
            messages.success(request, "El estado del hilo se ha actualizado.")
            return redirect("detalle", id=id)
    # Si el otro vecino ya cambió el estado, no repetir la transición antigua.
    form.data = form.data.copy()
    form.data["estado"] = SIGUIENTE[hilo["estado"]]
    return _detalle(request, hilo, estado=form)


@require_POST
def guardar(request, id):
    # Favoritos privados de este navegador. No se piden cuentas a los vecinos.
    _hilo(id)
    ids = _guardados(request)
    if id in ids:
        ids.remove(id)
        messages.success(request, "Hilo eliminado de tus guardados.")
    else:
        ids.append(id)
        messages.success(request, "Hilo guardado en este navegador.")
    destino = request.POST.get("volver", "")
    if not url_has_allowed_host_and_scheme(destino, {request.get_host()}, require_https=request.is_secure()):
        destino = reverse("inicio")
    response = redirect(destino)
    response.set_signed_cookie("favoritos", " ".join(ids[-60:]), max_age=31536000,
                               httponly=True, secure=request.is_secure(), samesite="Lax")
    return response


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
