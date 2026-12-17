"""Pruebas de adjuntos en Firestore sin credenciales ni consumo de cuota."""

from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from django.utils.http import parse_header_parameters

from . import archivos

BLOQUE = 768 * 1024


class FirestoreEnMemoria:
    def __init__(self):
        self.documentos = {}
        self.bloques_leidos = 0
        self.lotes = 0
        self.fallar_en_lote = None

    def document(self, ruta):
        identificador = ruta.rsplit("/", 1)[-1]

        def leer():
            datos = self.documentos.get(ruta)
            return SimpleNamespace(id=identificador, exists=datos is not None, to_dict=lambda: datos)

        return SimpleNamespace(id=identificador, path=ruta, get=leer)

    def get_all(self, referencias):
        # Firestore no garantiza el orden de los documentos devueltos.
        bloques = [ref.get() for ref in referencias]
        self.bloques_leidos += len(bloques)
        return reversed(bloques)

    def batch(self):
        return Lote(self)


class Lote:
    def __init__(self, db):
        self.db = db
        self.documentos = db.documentos.copy()

    def create(self, ref, datos):
        if ref.path in self.documentos:
            raise ValueError("El documento ya existe")
        self.documentos[ref.path] = datos

    def delete(self, ref):
        self.documentos.pop(ref.path, None)

    def commit(self):
        self.db.lotes += 1
        if self.db.lotes == self.db.fallar_en_lote:
            raise OSError("Fallo al confirmar el lote")
        self.db.documentos = self.documentos


@override_settings(MODO_DEMO=False, ADJUNTOS_FIRESTORE=True, FIREBASE_STORAGE_BUCKET="")
class AdjuntosSparkTests(SimpleTestCase):
    def setUp(self):
        self.db = FirestoreEnMemoria()
        self.firestore = self.enterContext(patch("tablon.spark.cliente_firestore", return_value=self.db))
        self.bucket = self.enterContext(patch("tablon.archivos.bucket"))

    def test_descarga_ordena_los_bloques_y_respeta_nombre_y_formato(self):
        contenido = b"%PDF-1.6" + b"a" * BLOQUE + b"b" * BLOQUE
        archivo = SimpleUploadedFile("Acta de reunión.PDF", contenido, content_type="text/html")
        ficha, = archivos.subir("plaza", [archivo])
        self.bucket.assert_not_called()
        self.assertRegex(ficha["url_publica"], r"/[a-f0-9]{32}_acta-de-reunion\.pdf/?$")
        self.assertEqual(ficha["tamano_bytes"], len(contenido))
        respuesta = self.client.get(ficha["url_publica"])
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.content, contenido)
        self.assertEqual(respuesta["Content-Type"], "application/pdf")
        modo, parametros = parse_header_parameters(respuesta["Content-Disposition"])
        self.assertEqual(modo, "attachment")
        self.assertEqual(parametros["filename"], archivo.name)

    def test_head_y_rango_que_cruza_dos_bloques(self):
        contenido = b"ID3" + b"a" * (BLOQUE - 3) + b"final" + b"b" * BLOQUE
        ficha, = archivos.subir("plaza", [SimpleUploadedFile("aviso.mp3", contenido)])
        url = ficha["url_publica"]
        cabecera = self.client.head(url)
        self.assertEqual(cabecera.status_code, 200)
        self.assertEqual(cabecera.content, b"")
        self.assertEqual(cabecera["Content-Length"], str(len(contenido)))
        self.assertEqual(cabecera["Accept-Ranges"], "bytes")
        self.assertEqual(self.db.bloques_leidos, 0)

        inicio, fin = BLOQUE - 2, BLOQUE + 1
        parte = self.client.get(url, HTTP_RANGE=f"bytes={inicio}-{fin}")
        self.assertEqual(parte.status_code, 206)
        self.assertEqual(parte.content, b"aafi")
        self.assertEqual(parte["Content-Length"], "4")
        self.assertEqual(parte["Content-Range"], f"bytes {inicio}-{fin}/{len(contenido)}")
        self.assertEqual(self.db.bloques_leidos, 2)

    def test_rango_fuera_del_archivo(self):
        ficha, = archivos.subir("plaza", [SimpleUploadedFile("acta.txt", b"Acta")])
        respuesta = self.client.get(ficha["url_publica"], HTTP_RANGE="bytes=4-")
        self.assertEqual(respuesta.status_code, 416)
        self.assertEqual(respuesta["Content-Range"], "bytes */4")

    def test_eliminar_borra_todos_los_bloques_e_invalida_el_enlace(self):
        adjuntos = archivos.subir("plaza", [SimpleUploadedFile("acta.txt", b"a" * (BLOQUE + 1))])
        self.assertTrue(self.db.documentos)
        archivos.eliminar(adjuntos)
        self.assertEqual(self.db.documentos, {})
        self.assertEqual(self.client.get(adjuntos[0]["url_publica"]).status_code, 404)

    @patch("tablon.spark.POR_LOTE", 1)
    def test_fallo_del_segundo_adjunto_retira_el_primero_y_los_bloques_sueltos(self):
        primero = SimpleUploadedFile("uno.txt", b"Acta")
        segundo = SimpleUploadedFile("dos.txt", b"a" * (BLOQUE + 1))
        # Ya se han guardado el primer archivo y un bloque del segundo.
        self.db.fallar_en_lote = 3
        with self.assertRaisesRegex(OSError, "Fallo al confirmar el lote"):
            archivos.subir("plaza", [primero, segundo])
        self.assertEqual(self.db.documentos, {})

    @override_settings(FIREBASE_STORAGE_BUCKET="demo.firebasestorage.app")
    def test_si_hay_bucket_se_prefiere_firebase_storage(self):
        contenedor = self.bucket.return_value
        contenedor.name = "demo.firebasestorage.app"
        ficha, = archivos.subir("plaza", [SimpleUploadedFile("acta.txt", b"Acta")])
        contenedor.blob.assert_called_once_with(ficha["ruta_storage"])
        contenedor.blob.return_value.upload_from_file.assert_called_once()
        self.firestore.assert_not_called()
