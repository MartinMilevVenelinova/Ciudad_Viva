"""Pruebas HTTP del tablón completo, sin tocar Firebase ni los datos del alumno."""

from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase

from . import repositorio


def texto(nombre):
    return SimpleUploadedFile(nombre, b"Parte de la brigada", content_type="text/plain")


class FlujosTablonTests(SimpleTestCase):
    datos = {
        "titulo": "Farola apagada en la plaza",
        "tipo": "incidencia",
        "tematica_id": "obras",
        "barrio": "Centro",
        "autor": "Laura",
        "descripcion": "Desde el lunes no funciona la luz junto al banco.",
    }

    def setUp(self):
        # Cada prueba comienza con un tablón vacío y su propia carpeta de adjuntos.
        carpeta = TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.enterContext(self.settings(MODO_DEMO=True, DEMO_DIR=Path(carpeta.name)))

    def publicar(self, **cambios):
        datos = {**self.datos, **cambios}
        respuesta = self.client.post("/publicar/", datos)
        self.assertEqual(respuesta.status_code, 302)
        hilo = next(h for h in repositorio.listar() if h["titulo"] == datos["titulo"])
        self.assertEqual(respuesta.url.split("#")[0], f"/hilo/{hilo['id']}/")
        return hilo["id"]

    def comprobar_contadores(self, abiertos, en_progreso, solucionados):
        # Se consulta el mismo endpoint que actualiza los contadores en el navegador.
        contadores = self.client.get("/contadores/").json()
        self.assertEqual(contadores["total"], abiertos + en_progreso + solucionados)
        self.assertEqual(contadores["abierto"], abiertos)
        self.assertEqual(contadores["progreso"], en_progreso)
        self.assertEqual(contadores["solucionado"], solucionados)

    def test_alta_y_respuesta_con_varios_documentos(self):
        clave = self.publicar(adjuntos=[texto("parte.txt"), texto("plano.txt")])
        ruta = f"/hilo/{clave}/"
        hilo = repositorio.obtener(clave)
        self.assertEqual(hilo["estado"], "abierto")
        self.assertEqual(hilo["tematica_nombre"], "Obras e Infraestructura")
        self.assertEqual(len(hilo["adjuntos"]), 2)

        respuesta = self.client.post(ruta + "responder/", {
            "autor": "Pablo", "mensaje": "Ya se ha enviado el aviso.",
            "adjuntos": [texto("aviso.txt"), texto("recibo.txt")],
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(repositorio.obtener(clave)["total_respuestas"], 1)
        comentario, = repositorio.respuestas(clave)
        self.assertFalse(comentario["es_cambio_estado"])
        self.assertEqual(len(comentario["adjuntos"]), 2)
        detalle = self.client.get(ruta)
        self.assertContains(detalle, "Ya se ha enviado el aviso.")
        for archivo in hilo["adjuntos"] + comentario["adjuntos"]:
            self.assertContains(detalle, archivo["nombre_original"])
            self.assertContains(detalle, archivo["url_publica"])

    def test_transiciones_reapertura_historial_y_contadores(self):
        self.comprobar_contadores(0, 0, 0)
        clave = self.publicar()
        ruta = f"/hilo/{clave}/estado/"
        self.comprobar_contadores(1, 0, 0)
        resumen = "Se ha cambiado la bombilla."
        for destino, nota, cifras in [
            ("progreso", "", (0, 1, 0)),
            ("solucionado", resumen, (0, 0, 1)),
            ("abierto", "", (1, 0, 0)),
        ]:
            respuesta = self.client.post(ruta, {
                "autor": "Pablo", "estado": destino, "resumen": nota,
            })
            self.assertEqual(respuesta.status_code, 302)
            hilo = repositorio.obtener(clave)
            self.assertEqual(hilo["estado"], destino)
            self.assertEqual(hilo["resumen_solucion"], nota)
            self.comprobar_contadores(*cifras)

        eventos = repositorio.respuestas(clave)
        self.assertEqual([e["estado_resultante"] for e in eventos],
                         ["progreso", "solucionado", "abierto"])
        self.assertTrue(all(e["es_cambio_estado"] for e in eventos))
        self.assertIn(resumen, eventos[1]["mensaje"])
        self.assertContains(self.client.get(f"/hilo/{clave}/"), resumen)

    def test_no_se_puede_saltar_un_estado_ni_cerrar_sin_resumen(self):
        clave = self.publicar()
        ruta = f"/hilo/{clave}/estado/"
        cerrar = {"autor": "Eva", "estado": "solucionado"}
        intento = self.client.post(ruta, {**cerrar, "resumen": "Reparado"})
        self.assertIn(intento.status_code, (200, 400))
        self.assertEqual(repositorio.respuestas(clave), [])
        self.client.post(ruta, {"autor": "Eva", "estado": "progreso"})
        intento = self.client.post(ruta, {**cerrar, "resumen": "   "})
        self.assertIn(intento.status_code, (200, 400))
        self.assertEqual(len(repositorio.respuestas(clave)), 1)
        self.comprobar_contadores(0, 1, 0)

    def test_filtros_combinados_exigen_todas_las_condiciones(self):
        self.publicar()
        # Cada ejemplo difiere en una sola condición respecto a la búsqueda.
        self.publicar(titulo="Farola del parque", tematica_id="seguridad")
        self.publicar(titulo="Farola en revisión", tipo="noticia")
        self.publicar(titulo="Banco roto")
        clave = self.publicar(titulo="Farola del puente")
        self.client.post(f"/hilo/{clave}/estado/", {"autor": "Ana", "estado": "progreso"})
        pagina = self.client.get("/", {
            "q": "FAROLA", "tipo": "incidencia", "tematica": "obras", "estado": "abierto",
        })
        self.assertContains(pagina, self.datos["titulo"])
        for titulo in ["Farola del parque", "Farola en revisión", "Banco roto", "Farola del puente"]:
            self.assertNotContains(pagina, titulo)
        self.comprobar_contadores(4, 1, 0)

    def test_rechaza_clasificacion_y_adjuntos_no_permitidos(self):
        for cambios in [{"tipo": "otro"}, {"tematica_id": "otra"},
                        {"adjuntos": [texto("error.exe"), texto("valido.txt")]}]:
            with self.subTest(campos=cambios.keys()):
                respuesta = self.client.post("/publicar/", {**self.datos, **cambios})
                self.assertIn(respuesta.status_code, (200, 400))
                self.assertEqual(repositorio.listar(), [])

    def test_el_detalle_muestra_los_textos_como_texto_y_no_como_html(self):
        entrada = "<script>alert(7)</script>"
        clave = self.publicar(descripcion=entrada)
        detalle = self.client.get(f"/hilo/{clave}/")
        self.assertNotContains(detalle, entrada)
        self.assertContains(detalle, "&lt;script&gt;alert(7)&lt;/script&gt;")

    def test_publicar_sin_token_csrf_no_guarda_nada(self):
        navegador = Client(enforce_csrf_checks=True)
        self.assertEqual(navegador.post("/publicar/", self.datos).status_code, 403)
        self.assertEqual(repositorio.listar(), [])

    def test_hilo_inexistente_devuelve_404(self):
        self.assertEqual(self.client.get("/hilo/" + "a" * 32 + "/").status_code, 404)
