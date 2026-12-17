"""Almacenamiento de adjuntos para hilos y respuestas."""

import logging
import re
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.urls import reverse
from django.utils.http import content_disposition_header
from django.utils.text import slugify

from . import spark
from .nube import bucket

logger = logging.getLogger(__name__)

# Usamos el MIME del formato validado, nunca el enviado por el navegador.
FORMATOS = {
    "jpg": ("imagen", "image/jpeg"),
    "jpeg": ("imagen", "image/jpeg"),
    "png": ("imagen", "image/png"),
    "webp": ("imagen", "image/webp"),
    "gif": ("imagen", "image/gif"),
    "mp4": ("video", "video/mp4"),
    "webm": ("video", "video/webm"),
    "mov": ("video", "video/quicktime"),
    "mp3": ("audio", "audio/mpeg"),
    "wav": ("audio", "audio/wav"),
    "ogg": ("audio", "audio/ogg"),
    "m4a": ("audio", "audio/mp4"),
    "pdf": ("documento", "application/pdf"),
    "txt": ("documento", "text/plain"),
    "doc": ("documento", "application/msword"),
    "docx": ("documento", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}


def _disco():
    return FileSystemStorage(location=settings.DEMO_DIR / "media", base_url="/media/")


def _subir_firebase(ruta, archivo, tipo, mime):
    contenedor = bucket()
    objeto = contenedor.blob(ruta)
    # Cada URL da acceso solo a su objeto. No se publica el bucket mediante ACL.
    token = str(uuid4())
    objeto.metadata = {"firebaseStorageDownloadTokens": token}
    objeto.content_disposition = content_disposition_header(tipo == "documento", archivo.name)
    objeto.upload_from_file(
        archivo, size=archivo.size, content_type=mime, rewind=True, if_generation_match=0
    )
    return (
        f"https://firebasestorage.googleapis.com/v0/b/{contenedor.name}/o/"
        f"{quote(ruta, safe='')}?alt=media&token={token}"
    )


def subir(hilo_id, archivos):
    """Recibe únicamente archivos que ya han pasado por el formulario."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", hilo_id):
        raise ValueError("Identificador de hilo no válido.")

    adjuntos = []
    try:
        for archivo in archivos:
            nombre = Path(archivo.name)
            extension = nombre.suffix[1:].lower()
            tipo, mime = FORMATOS[extension]
            # El UUID evita colisiones y el nombre original se conserva en Firestore.
            base = slugify(nombre.stem)[:90] or "archivo"
            ruta = f"hilos/{hilo_id}/{uuid4().hex}_{base}.{extension}"
            if settings.MODO_DEMO:
                disco = _disco()
                ruta = disco.save(ruta, archivo)
                url = disco.url(ruta)
            elif settings.ADJUNTOS_FIRESTORE and not settings.FIREBASE_STORAGE_BUCKET:
                nombre_seguro = ruta.rsplit("/", 1)[1]
                url = reverse("adjunto_spark", args=[hilo_id, nombre_seguro])
                spark.guardar(hilo_id, nombre_seguro, archivo)
            else:
                url = _subir_firebase(ruta, archivo, tipo, mime)
            adjuntos.append({
                "nombre_original": archivo.name,
                "tipo_media": tipo,
                "tamano_bytes": archivo.size,
                "url_publica": url,
                "ruta_storage": ruta,
            })
    except Exception:
        # Firebase no incluye Storage en las transacciones de Firestore.
        eliminar(adjuntos)
        raise
    return adjuntos


def eliminar(adjuntos):
    """Intenta deshacer cada subida sin ocultar el error que originó la limpieza."""
    for adjunto in adjuntos:
        ruta = adjunto["ruta_storage"]
        try:
            if settings.MODO_DEMO:
                _disco().delete(ruta)
            elif adjunto["url_publica"].startswith("/adjuntos/"):
                _, hilo_id, nombre = ruta.split("/")
                spark.eliminar(hilo_id, nombre, adjunto["tamano_bytes"])
            else:
                bucket().blob(ruta).delete()
        except Exception:
            logger.exception("No se pudo retirar el adjunto %s.", ruta)
