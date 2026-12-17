"""Adjuntos para la práctica con Spark, cuando no hay un bucket de Storage."""
import logging
import re
from math import ceil

from django.conf import settings
from django.http import Http404, HttpResponse
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_safe

from .nube import cliente_firestore

log = logging.getLogger(__name__)
# Firestore admite 1 MiB por documento y 10 MiB por petición, incluida la envoltura.
BLOQUE = 768 * 1024
POR_LOTE = 10


def _ruta(id, nombre):
    return f"hilos/{id}/adjuntos/{nombre}"


def _bloque(db, ruta, numero):
    return db.document(f"{ruta}/bloques/{numero:04d}")


def eliminar(id, nombre, tamano):
    # Borrar el documento padre no elimina automáticamente sus subcolecciones.
    db = cliente_firestore()
    ruta = _ruta(id, nombre)
    lote = db.batch()
    for i in range(ceil(tamano / BLOQUE)):
        lote.delete(_bloque(db, ruta, i))
    lote.delete(db.document(ruta))
    lote.commit()


def guardar(id, nombre, archivo):
    db = cliente_firestore()
    ruta = _ruta(id, nombre)
    archivo.seek(0)
    cantidad = ceil(archivo.size / BLOQUE)
    try:
        for inicio in range(0, cantidad, POR_LOTE):
            lote = db.batch()
            fin = min(inicio + POR_LOTE, cantidad)
            for i in range(inicio, fin):
                datos = archivo.read(BLOQUE)
                if len(datos) != min(BLOQUE, archivo.size - i * BLOQUE):
                    raise OSError("El archivo recibido está incompleto.")
                lote.create(_bloque(db, ruta, i), {"datos": datos})
            # La ficha aparece solo cuando se han escrito todos los bloques.
            if fin == cantidad:
                lote.create(db.document(ruta), {"nombre": archivo.name, "tamano": archivo.size})
            lote.commit()
    except Exception:
        try:
            eliminar(id, nombre, archivo.size)
        except Exception:
            log.exception("No se pudieron retirar los bloques de %s.", nombre)
        raise


def _intervalo(cabecera, tamano):
    """Interpreta el rango único que piden los reproductores al avanzar."""
    m = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", cabecera)
    if not m or not any(m.groups()):
        raise ValueError
    a, b = m.groups()
    inicio = int(a) if a else max(tamano - int(b), 0)
    fin = min(int(b), tamano - 1) if a and b else tamano - 1
    if inicio > fin:
        raise ValueError
    return inicio, fin


@require_safe
def descargar(request, id, nombre):
    from .archivos import FORMATOS

    if settings.MODO_DEMO or not settings.ADJUNTOS_FIRESTORE:
        raise Http404
    seguro = re.fullmatch(r"[a-f0-9]{32}_[a-z0-9_-]{1,90}\.([a-z0-9]+)", nombre)
    if not seguro or seguro[1] not in FORMATOS or len(id) > 128:
        raise Http404
    db = cliente_firestore()
    ruta = _ruta(id, nombre)
    ficha = db.document(ruta).get()
    if not ficha.exists:
        raise Http404
    meta = ficha.to_dict()
    tamano = meta["tamano"]
    parcial = "Range" in request.headers and request.method == "GET"
    inicio, fin = 0, tamano - 1
    if parcial:
        try:
            inicio, fin = _intervalo(request.headers["Range"], tamano)
        except ValueError:
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{tamano}"})

    contenido = b""
    if request.method == "GET":
        # get_all no promete orden. Se descarga solo lo necesario para este rango.
        numeros = range(inicio // BLOQUE, fin // BLOQUE + 1)
        referencias = [_bloque(db, ruta, i) for i in numeros]
        partes = {d.id: d.to_dict()["datos"] for d in db.get_all(referencias) if d.exists}
        if len(partes) != len(referencias):
            raise Http404
        datos = b"".join(partes[f"{i:04d}"] for i in numeros)
        offset = inicio % BLOQUE
        contenido = datos[offset:offset + fin - inicio + 1]

    tipo, mime = FORMATOS[seguro[1]]
    respuesta = HttpResponse(contenido, content_type=mime, status=206 if parcial else 200)
    respuesta["Content-Disposition"] = content_disposition_header(tipo == "documento", meta["nombre"])
    respuesta["Content-Security-Policy"] = "default-src 'none'; sandbox"
    respuesta["Cache-Control"] = "private, max-age=3600"
    respuesta["Accept-Ranges"] = "bytes"
    respuesta["Content-Length"] = fin - inicio + 1
    if parcial:
        respuesta["Content-Range"] = f"bytes {inicio}-{fin}/{tamano}"
    return respuesta
