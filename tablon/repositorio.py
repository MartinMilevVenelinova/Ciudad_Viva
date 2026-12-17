"""Acceso a Firestore. La demostración local se activa solo con MODO_DEMO."""

import json
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from threading import RLock
from uuid import uuid4

from django.conf import settings
from django.utils import timezone

from .dominio import ESTADOS, SIGUIENTE, TEMATICAS, TIPOS


def _db():
    # En local, ni se inicializa Firebase ni se necesitan credenciales.
    from .nube import cliente_firestore

    return cliente_firestore()


def _documento(snapshot):
    return {**snapshot.to_dict(), "id": snapshot.id}


@lru_cache(maxsize=1)
def _catalogo(db):
    """Solo se leen las seis temáticas fijas una vez por cliente."""
    coleccion = db.collection("tematicas")
    existentes = {doc.id: _documento(doc) for doc in coleccion.stream()}
    faltan = [tema for tema in TEMATICAS if tema["id"] not in existentes]
    if faltan:
        lote = db.batch()
        for tema in faltan:
            clave = tema["id"]
            campos = {k: v for k, v in tema.items() if k != "id"}
            lote.set(coleccion.document(clave), campos)
            existentes[clave] = tema
        lote.commit()
    return [existentes[tema["id"]] for tema in TEMATICAS]


def tematicas():
    catalogo = TEMATICAS if settings.MODO_DEMO else _catalogo(_db())
    return [tema.copy() for tema in catalogo]


# La demo usa un único proceso. El cerrojo protege sus hilos de ejecución y
# el reemplazo atómico evita dejar un fichero a medio escribir si hay un error.
_cerrojo = RLock()


@contextmanager
def _demo(escribir=False):
    ruta = settings.DEMO_DIR / "tablon.json"
    with _cerrojo:
        if ruta.exists():
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        else:
            datos = {"hilos": {}, "respuestas": {}}
        yield datos
        if escribir:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            temporal = ruta.with_suffix(".tmp")
            contenido = json.dumps(datos, ensure_ascii=False, default=datetime.isoformat)
            temporal.write_text(contenido, encoding="utf-8")
            temporal.replace(ruta)


def _local(clave, campos):
    # JSON guarda las fechas como texto. Las vistas reciben el mismo tipo
    # datetime que devuelve Firestore, sea cual sea el modo de ejecución.
    doc = {**campos, "id": clave}
    for campo in ("creado_en", "actualizado_en", "creada_en"):
        if campo in doc:
            doc[campo] = datetime.fromisoformat(doc[campo])
    return doc


def listar():
    if settings.MODO_DEMO:
        with _demo() as datos:
            # Si dos altas comparten marca de tiempo, la última va primero.
            hilos = [_local(k, v) for k, v in reversed(datos["hilos"].items())]
        return sorted(hilos, key=lambda hilo: hilo["creado_en"], reverse=True)
    consulta = _db().collection("hilos").order_by("creado_en", direction="DESCENDING")
    return [_documento(doc) for doc in consulta.stream()]


def obtener(id):
    clave = str(id)
    if settings.MODO_DEMO:
        with _demo() as datos:
            hilo = datos["hilos"].get(clave)
            return _local(clave, hilo) if hilo else None
    doc = _db().collection("hilos").document(clave).get()
    return _documento(doc) if doc.exists else None


def respuestas(id):
    clave = str(id)
    if settings.MODO_DEMO:
        with _demo() as datos:
            filas = datos["respuestas"].get(clave, {})
            mensajes = [_local(k, v) for k, v in filas.items()]
        return sorted(mensajes, key=lambda item: item["creada_en"])
    hilo = _db().collection("hilos").document(clave)
    consulta = hilo.collection("respuestas").order_by("creada_en")
    return [_documento(doc) for doc in consulta.stream()]


def _texto(valor):
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("Falta un campo obligatorio.")
    return valor.strip()


def crear(id, datos, adjuntos):
    clave = str(id)
    if datos.get("tipo") not in dict(TIPOS):
        raise ValueError("Tipo de hilo desconocido.")
    tema = next((t for t in tematicas() if t["id"] == datos.get("tematica_id")), None)
    if tema is None:
        raise ValueError("Temática desconocida.")
    ahora = timezone.now()
    # Desnormalizar estos tres campos evita consultar el catálogo por cada hilo.
    hilo = {
        "titulo": _texto(datos.get("titulo")),
        "tipo": datos["tipo"],
        "estado": "abierto",
        "barrio": _texto(datos.get("barrio")),
        "autor": _texto(datos.get("autor")),
        "descripcion": _texto(datos.get("descripcion")),
        "resumen_solucion": "",
        "tematica_id": tema["id"],
        "tematica_nombre": tema["nombre"],
        "tematica_icono": tema["icono"],
        "tematica_color": tema["color"],
        "adjuntos": adjuntos,
        "total_respuestas": 0,
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    if settings.MODO_DEMO:
        with _demo(escribir=True) as db:
            if clave in db["hilos"]:
                raise ValueError("Este hilo ya existe.")
            db["hilos"][clave] = hilo
    else:
        _db().collection("hilos").document(clave).create(hilo)
    return clave


def _guardar(id, respuesta, resumen=""):
    """Guarda el comentario o evento y actualiza su hilo en una sola operación."""
    clave, rid = str(id), uuid4().hex

    def cambios(hilo):
        ahora = timezone.now()
        respuesta["creada_en"] = ahora
        campos = {"actualizado_en": ahora}
        if respuesta["es_cambio_estado"]:
            estado = respuesta["estado_resultante"]
            if SIGUIENTE[hilo["estado"]] != estado:
                raise ValueError("El hilo ya no admite ese cambio de estado.")
            campos.update(estado=estado, resumen_solucion=resumen)
        else:
            # Los eventos automáticos aparecen en el historial sin contar como comentarios.
            campos["total_respuestas"] = hilo["total_respuestas"] + 1
        return campos

    if settings.MODO_DEMO:
        with _demo(escribir=True) as db:
            hilo = db["hilos"][clave]
            hilo.update(cambios(hilo))
            db["respuestas"].setdefault(clave, {})[rid] = respuesta
        return rid

    from google.cloud.firestore import transactional

    db = _db()
    ref = db.collection("hilos").document(clave)
    destino = ref.collection("respuestas").document(rid)

    @transactional
    def registrar(transaccion):
        # Si alguien responde a la vez, Firestore reintenta leyendo el contador
        # actualizado. También se comprueba la transición dentro de la transacción.
        original = ref.get(transaction=transaccion)
        if not original.exists:
            raise KeyError(clave)
        transaccion.update(ref, cambios(original.to_dict()))
        transaccion.create(destino, respuesta)

    registrar(db.transaction())
    return rid


def responder(id, autor, mensaje, adjuntos):
    return _guardar(id, {
        "autor": _texto(autor),
        "mensaje": _texto(mensaje),
        "es_cambio_estado": False,
        "estado_resultante": "",
        "adjuntos": adjuntos,
    })


def cambiar_estado(id, autor, estado, resumen=""):
    if estado not in dict(ESTADOS):
        raise ValueError("Estado desconocido.")
    resumen = _texto(resumen) if estado == "solucionado" else ""
    mensaje = {
        "progreso": "El hilo está en progreso.",
        "solucionado": f"Hilo solucionado. {resumen}",
        "abierto": "Se ha reabierto el hilo.",
    }[estado]
    # Al reabrir, el resumen anterior se conserva en el evento de solución.
    return _guardar(id, {
        "autor": _texto(autor),
        "mensaje": mensaje,
        "es_cambio_estado": True,
        "estado_resultante": estado,
        "adjuntos": [],
    }, resumen)
