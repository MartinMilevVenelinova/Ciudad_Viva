"""Las pruebas de Storage no necesitan una cuenta ni consumen cuota de Firebase."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from django.utils.datastructures import MultiValueDict

from . import archivos
from .forms import MAX_BYTES, EstadoForm, HiloForm, RespuestaForm


def texto():
    return SimpleUploadedFile("Acta del día.TXT", b"Nueva fuente en la plaza")


def respuesta(*ficheros):
    return RespuestaForm(
        {"autor": "Raquel", "mensaje": "Adjunto los detalles."},
        MultiValueDict({"adjuntos": list(ficheros)}),
    )


class FormulariosTests(SimpleTestCase):
    def test_adjuntar_es_opcional(self):
        form = respuesta()
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["adjuntos"], [])

    def test_valida_todos_incluso_si_el_ultimo_es_correcto(self):
        datos = {"titulo": "Fuente", "autor": "Iván", "barrio": "Centro",
                 "tipo": "anuncio", "tematica_id": "obras", "descripcion": "Nueva fuente"}
        ficheros = MultiValueDict({"adjuntos": [SimpleUploadedFile("a.exe", b"exe"), texto()]})
        form = HiloForm(datos, ficheros)
        self.assertFalse(form.is_valid())
        self.assertEqual(list(form.errors), ["adjuntos"])

    def test_tamano_por_archivo_inclusivo(self):
        fichero = texto()
        # Simulamos el tamaño que entrega Django sin crear un fichero de 15 MB.
        fichero.size = MAX_BYTES
        self.assertTrue(respuesta(fichero, texto()).is_valid())
        fichero.size += 1
        self.assertIn("15 MB", respuesta(texto(), fichero).errors["adjuntos"][0])

    def test_cabeceras_incorrectas_y_archivo_vacio(self):
        for nombre, contenido in [("a.jpg", b"texto"), ("b.docx", b"PK"), ("vacio.txt", b"")]:
            with self.subTest(nombre=nombre):
                self.assertIn("adjuntos", respuesta(SimpleUploadedFile(nombre, contenido)).errors)

    def test_formatos_admitidos_y_lectura_desde_el_principio(self):
        word = BytesIO()
        with ZipFile(word, "w") as paquete:
            paquete.writestr("word/document.xml", b"<document/>")
        firmas = {
            "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n",
            "webp": b"RIFF1234WEBP", "gif": b"GIF89a", "mp4": b"1234ftyp",
            "webm": b"\x1a\x45\xdf\xa3", "mov": b"1234moov", "mp3": b"ID3",
            "wav": b"RIFF1234WAVE", "ogg": b"OggS", "m4a": b"1234ftyp",
            "pdf": b"%PDF-1.6", "txt": b"texto", "doc": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
            "docx": word.getvalue(),
        }
        self.assertEqual(set(firmas), set(archivos.FORMATOS))
        for ext, cabecera in firmas.items():
            with self.subTest(ext=ext):
                fichero = SimpleUploadedFile(f"ejemplo.{ext}", cabecera)
                form = respuesta(fichero, texto())
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(len(form.cleaned_data["adjuntos"]), 2)
                self.assertEqual(fichero.read(), cabecera)

    def test_resumen_obligatorio_solo_al_solucionar(self):
        datos = {"autor": "Andrea", "estado": "solucionado", "resumen": " "}
        self.assertIn("resumen", EstadoForm(datos).errors)
        self.assertTrue(EstadoForm({**datos, "estado": "progreso"}).is_valid())
        self.assertTrue(EstadoForm({**datos, "resumen": "Han reparado la fuente."}).is_valid())


class AlmacenamientoTests(SimpleTestCase):
    def test_demo_guarda_dos_nombres_iguales_sin_sobrescribir(self):
        with TemporaryDirectory() as carpeta, override_settings(MODO_DEMO=True, DEMO_DIR=Path(carpeta)):
            adjuntos = archivos.subir("plaza", [texto(), texto()])
            self.assertNotEqual(adjuntos[0]["ruta_storage"], adjuntos[1]["ruta_storage"])
            for adjunto in adjuntos:
                ruta = adjunto["ruta_storage"]
                self.assertEqual(adjunto["url_publica"], "/media/" + ruta)
                self.assertEqual((Path(carpeta) / "media" / ruta).read_bytes(), texto().read())
            archivos.eliminar(adjuntos)
            self.assertFalse(list(Path(carpeta).rglob("*.txt")))

    @override_settings(MODO_DEMO=False, FIREBASE_STORAGE_BUCKET="demo.firebasestorage.app")
    @patch("tablon.archivos.bucket")
    def test_firebase_url_con_token_y_metadatos(self, bucket):
        contenedor = bucket.return_value
        contenedor.name = "demo.firebasestorage.app"
        objeto = contenedor.blob.return_value
        ficha, = archivos.subir("plaza", [texto()])
        self.assertEqual(ficha["nombre_original"], texto().name)
        self.assertEqual(ficha["tipo_media"], "documento")
        self.assertEqual(ficha["tamano_bytes"], texto().size)
        self.assertRegex(ficha["ruta_storage"], r"^hilos/plaza/[a-f0-9]{32}_acta-del-dia\.txt$")
        url = urlsplit(ficha["url_publica"])
        self.assertIn("/o/hilos%2Fplaza%2F", url.path)
        self.assertEqual(parse_qs(url.query)["token"], [objeto.metadata["firebaseStorageDownloadTokens"]])
        self.assertTrue(objeto.content_disposition.startswith("attachment"))
        self.assertEqual(objeto.upload_from_file.call_args.kwargs["content_type"], "text/plain")
        objeto.make_public.assert_not_called()

    @override_settings(MODO_DEMO=False, FIREBASE_STORAGE_BUCKET="demo.firebasestorage.app")
    @patch("tablon.archivos.bucket")
    def test_deshace_una_subida_parcial(self, bucket):
        primero, segundo = Mock(), Mock()
        segundo.upload_from_file.side_effect = OSError("Fallo de conexión")
        blob = bucket.return_value.blob
        blob.side_effect = [primero, segundo, primero]
        with self.assertRaises(OSError):
            archivos.subir("plaza", [texto(), texto()])
        self.assertEqual(blob.call_args_list[0], blob.call_args_list[2])
        primero.delete.assert_called_once_with()
