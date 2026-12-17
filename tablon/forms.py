"""Validaciones de los formularios del tablón, también cuando se omite JavaScript."""

from pathlib import Path
from zipfile import BadZipFile, ZipFile

from django import forms
from django.core.exceptions import ValidationError

from .archivos import FORMATOS
from .dominio import ESTADOS, TEMATICAS, TIPOS

MAX_BYTES = 15 * 1024 * 1024


def _cabecera_valida(archivo, extension):
    """Detecta formatos disfrazados. No sustituye a un análisis antivirus."""
    try:
        inicio = archivo.read(512)
        if extension == "docx":
            # Comprobamos la estructura de Word sin descomprimir el contenido.
            with ZipFile(archivo) as paquete:
                return "word/document.xml" in paquete.namelist()
        if extension == "txt":
            return b"\x00" not in inicio or inicio.startswith((b"\xff\xfe", b"\xfe\xff"))
        if extension in ("mp4", "m4a", "mov"):
            return inicio[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free")
        if extension in ("webp", "wav"):
            marca = b"WEBP" if extension == "webp" else b"WAVE"
            return inicio.startswith(b"RIFF") and inicio[8:12] == marca
        if extension == "mp3":
            return inicio.startswith(b"ID3") or (
                len(inicio) >= 2 and inicio[0] == 0xFF and inicio[1] & 0xE0 == 0xE0
            )
        firmas = {
            "jpg": b"\xff\xd8\xff",
            "jpeg": b"\xff\xd8\xff",
            "png": b"\x89PNG\r\n\x1a\n",
            "gif": (b"GIF87a", b"GIF89a"),
            "webm": b"\x1a\x45\xdf\xa3",
            "ogg": b"OggS",
            "pdf": b"%PDF-",
            "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", b"{\\rtf"),
        }
        return inicio.startswith(firmas[extension])
    except (BadZipFile, UnicodeError, NotImplementedError):
        return False
    finally:
        # La subida posterior debe empezar por el primer byte.
        archivo.seek(0)


def validar_adjunto(archivo):
    extension = Path(archivo.name).suffix[1:].lower()
    if extension not in FORMATOS or any(ord(c) < 32 for c in archivo.name):
        raise ValidationError(f"Archivo no admitido «{archivo.name}».")
    if archivo.size > MAX_BYTES:
        raise ValidationError(f"«{archivo.name}» supera los 15 MB por archivo.")
    if not _cabecera_valida(archivo, extension):
        raise ValidationError(f"El contenido de «{archivo.name}» no coincide con su formato.")


class SelectorMultiple(forms.FileInput):
    allow_multiple_selected = True


class AdjuntosField(forms.FileField):
    def __init__(self):
        super().__init__(
            label="Adjuntos", required=False, validators=[validar_adjunto],
            widget=SelectorMultiple(attrs={"accept": ",".join(f".{ext}" for ext in FORMATOS)}),
        )

    def clean(self, data, initial=None):
        if not data:
            return []
        archivos = data if isinstance(data, (tuple, list)) else [data]
        # FileField valida por separado TODOS los ficheros, incluido el primero.
        validar = super().clean
        return [validar(archivo, initial) for archivo in archivos]


class HiloForm(forms.Form):
    titulo = forms.CharField(label="Título", max_length=140)
    tipo = forms.ChoiceField(label="Tipo", choices=[("", "Elige un tipo"), *TIPOS])
    tematica_id = forms.ChoiceField(
        label="Temática",
        choices=[("", "Elige una temática")] + [(t["id"], t["nombre"]) for t in TEMATICAS],
    )
    barrio = forms.CharField(label="Barrio o zona", max_length=80)
    autor = forms.CharField(label="Tu nombre", max_length=80)
    descripcion = forms.CharField(
        label="Descripción", max_length=4000, widget=forms.Textarea(attrs={"rows": 5})
    )
    adjuntos = AdjuntosField()


class RespuestaForm(forms.Form):
    autor = forms.CharField(label="Tu nombre", max_length=80)
    mensaje = forms.CharField(
        label="Mensaje", max_length=3000, widget=forms.Textarea(attrs={"rows": 4})
    )
    adjuntos = AdjuntosField()


class EstadoForm(forms.Form):
    autor = forms.CharField(label="Tu nombre", max_length=80)
    estado = forms.ChoiceField(choices=ESTADOS, widget=forms.HiddenInput)
    resumen = forms.CharField(
        label="Resumen de la solución", required=False, max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def clean_resumen(self):
        if self.cleaned_data.get("estado") != "solucionado":
            return ""
        if not self.cleaned_data["resumen"]:
            raise ValidationError("Explica cómo se ha solucionado antes de cerrar el hilo.")
        return self.cleaned_data["resumen"]
