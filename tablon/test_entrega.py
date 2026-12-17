"""Controles de la demo, integridad de adjuntos y presentación del tablón."""
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from . import repositorio as repo


class EntregaTests(SimpleTestCase):
    def setUp(self):
        carpeta = TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.enterContext(override_settings(MODO_DEMO=True, DEMO_DIR=Path(carpeta.name)))

    def ejemplos(self):
        call_command("cargar_demo", stdout=StringIO())

    def test_formulario_nuevo_sin_errores(self):
        pagina = self.client.get("/publicar/")
        self.assertFalse(pagina.context["form"].is_bound)
        self.assertNotContains(pagina, "errorlist")
        self.assertContains(pagina, "multipart/form-data")

    def test_ejemplos_no_se_duplican(self):
        self.ejemplos()
        self.ejemplos()
        self.assertEqual(len(repo.listar()), 6)
        self.assertEqual(len({h["tematica_id"] for h in repo.listar()}), 6)

    @override_settings(MODO_DEMO=False)
    def test_ejemplos_nunca_se_cargan_en_la_nube(self):
        with self.assertRaises(CommandError):
            self.ejemplos()

    def test_acentos_contadores_y_orden(self):
        self.ejemplos()
        self.assertContains(self.client.get("/?q=chamberi"), "Olavide")
        cifras = self.client.get("/contadores/?tipo=noticia").json()
        self.assertEqual(cifras["total"], 2)
        self.assertEqual(cifras["progreso"], 1)
        self.assertEqual(self.client.get("/?orden=respuestas").context["hilos"][0]["total_respuestas"], 3)

    def test_marcadores_privados_y_retorno_local(self):
        self.ejemplos()
        enlace = "/hilo/ejemplo-bici/guardar/"
        respuesta = self.client.post(enlace, {"volver": "//externo.invalid/"})
        self.assertRedirects(respuesta, "/")
        self.assertContains(self.client.get("/guardados/"), "Madrid Río")
        self.assertNotContains(self.client_class().get("/guardados/"), "Madrid Río")
        self.client.post(enlace)
        self.assertNotContains(self.client.get("/guardados/"), "Madrid Río")

    def test_etiquetas_html_y_descarga_documental(self):
        self.ejemplos()
        archivos = [SimpleUploadedFile(nombre, datos) for nombre, datos in [
            ("plano.png", b"\x89PNG\r\n\x1a\n"),
            ("reunion.webm", b"\x1a\x45\xdf\xa3"),
            ("mensaje.mp3", b"ID3"), ("acta.txt", b"Acuerdo"),
        ]]
        ruta = "/hilo/ejemplo-bici/"
        self.client.post(ruta + "responder/", {
            "autor": "Eva", "mensaje": "Adjuntos", "adjuntos": archivos,
        })
        pagina = self.client.get(ruta)
        for etiqueta in ("data-ampliar", "<audio controls", "<video controls", 'download="acta.txt"'):
            self.assertContains(pagina, etiqueta)
        url = repo.respuestas("ejemplo-bici")[-1]["adjuntos"][-1]["url_publica"]
        fichero = self.client.get(url)
        self.assertEqual(fichero.status_code, 200)
        self.assertIn("attachment", fichero["Content-Disposition"])
        self.assertEqual(b"".join(fichero.streaming_content), b"Acuerdo")

    def test_adjuntos_de_demo_inaccesibles_fuera_de_la_demo(self):
        archivo = settings.DEMO_DIR / "media/hilos/ejemplo/aviso.txt"
        archivo.parent.mkdir(parents=True)
        archivo.write_text("Solo local", encoding="utf-8")
        with override_settings(MODO_DEMO=False):
            self.assertEqual(self.client.get("/media/hilos/ejemplo/aviso.txt").status_code, 404)

    def test_fallo_de_escritura_limpia_adjuntos(self):
        with patch.object(repo, "crear", side_effect=OSError("Sin conexión")), self.assertLogs("tablon.views"):
            respuesta = self.client.post("/publicar/", {
                "autor": "Rita", "barrio": "Sur", "titulo": "Recogida", "descripcion": "Jueves",
                "tematica_id": "limpieza", "tipo": "anuncio",
                "adjuntos": SimpleUploadedFile("acta.txt", b"Acta"),
            })
        self.assertContains(respuesta, "No se pudo publicar")
        self.assertFalse(list(settings.DEMO_DIR.rglob("*.txt")))
        self.assertEqual(repo.listar(), [])
