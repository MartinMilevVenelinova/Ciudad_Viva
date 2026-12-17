"""Comprobaciones de persistencia sin enviar datos al Firebase del alumno."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from . import repositorio as repo
from .dominio import TEMATICAS

DATOS = {
    "titulo": "Bache en la rotonda",
    "tipo": "incidencia",
    "tematica_id": "obras",
    "barrio": "Retiro",
    "autor": "Ana",
    "descripcion": "Junto al paso de cebra.",
}


class RepositorioLocalTests(SimpleTestCase):
    def setUp(self):
        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.enterContext(override_settings(MODO_DEMO=True, DEMO_DIR=Path(temporal.name)))
        repo.crear("a", DATOS, [])

    def test_creacion_y_consulta(self):
        repo.crear("b", {**DATOS, "estado": "solucionado"}, [])
        self.assertEqual([h["id"] for h in repo.listar()], ["b", "a"])
        hilo = repo.obtener("b")
        self.assertEqual(hilo["estado"], "abierto")
        self.assertEqual(hilo["tematica_nombre"], "Obras e Infraestructura")
        self.assertTrue(timezone.is_aware(hilo["creado_en"]))
        self.assertEqual(hilo["creado_en"], hilo["actualizado_en"])
        self.assertIsNone(repo.obtener("no-existe"))
        with self.assertRaises(ValueError):
            repo.crear("a", DATOS, [])

    def test_tipo_y_tematica_invalidos(self):
        for campo in ("tipo", "tematica_id"):
            with self.subTest(campo=campo), self.assertRaises(ValueError):
                repo.crear("b", {**DATOS, campo: "inventado"}, [])
        self.assertIsNone(repo.obtener("b"))

    def test_ciclo_y_respuestas(self):
        archivo = {"nombre_original": "plano.pdf", "tamano_bytes": 100}
        repo.cambiar_estado("a", "Ana", "progreso")
        repo.responder("a", "Carlos", "Adjunto el plano.", [archivo])
        repo.cambiar_estado("a", "Ana", "solucionado", "Ya está asfaltado.")
        self.assertEqual(repo.obtener("a")["resumen_solucion"], "Ya está asfaltado.")
        repo.cambiar_estado("a", "Ana", "abierto")
        hilo = repo.obtener("a")
        self.assertEqual(hilo["estado"], "abierto")
        self.assertEqual(hilo["resumen_solucion"], "")
        self.assertEqual(hilo["total_respuestas"], 1)
        mensajes = repo.respuestas("a")
        self.assertEqual(len(mensajes), 4)
        self.assertEqual(mensajes[1]["adjuntos"], [archivo])
        self.assertIn("Ya está asfaltado.", mensajes[2]["mensaje"])
        cambios = [m["estado_resultante"] for m in mensajes if m["es_cambio_estado"]]
        self.assertEqual(cambios, ["progreso", "solucionado", "abierto"])

    def test_errores_no_dejan_cambios_parciales(self):
        with self.assertRaises(ValueError):
            repo.cambiar_estado("a", "Ana", "solucionado", "Sin iniciar.")
        repo.cambiar_estado("a", "Ana", "progreso")
        with self.assertRaises(ValueError):
            repo.cambiar_estado("a", "Ana", "solucionado", "   ")
        with self.assertRaises(KeyError):
            repo.responder("ausente", "Luis", "Hola", [])
        self.assertEqual(repo.obtener("a")["estado"], "progreso")
        self.assertEqual(len(repo.respuestas("a")), 1)
        self.assertEqual(repo.respuestas("ausente"), [])

    def test_respuestas_simultaneas(self):
        with ThreadPoolExecutor(max_workers=3) as grupo:
            ids = list(grupo.map(lambda n: repo.responder("a", "Ana", str(n), []), range(6)))
        self.assertEqual(len(set(ids)), 6)
        self.assertEqual(repo.obtener("a")["total_respuestas"], 6)
        self.assertEqual(len(repo.respuestas("a")), 6)


@override_settings(MODO_DEMO=False)
class FirestoreSimuladoTests(SimpleTestCase):
    def setUp(self):
        self.db = self.enterContext(patch("tablon.nube.cliente_firestore")).return_value
        self.temas, self.hilos = Mock(), Mock()
        self.db.collection.side_effect = {"tematicas": self.temas, "hilos": self.hilos}.__getitem__
        self.addCleanup(repo._catalogo.cache_clear)

    def test_catalogo_inicial_y_documento(self):
        self.temas.stream.return_value = []
        repo.crear("a", DATOS, [])
        self.assertEqual(self.db.batch.return_value.set.call_count, len(TEMATICAS))
        self.db.batch.return_value.commit.assert_called_once()
        self.hilos.document.assert_called_once_with("a")
        creado = self.hilos.document.return_value.create.call_args.args[0]
        self.assertEqual(creado["estado"], "abierto")
        self.assertEqual(creado["tematica_id"], "obras")
        self.assertNotIn("id", creado)

    def test_consultas_ordenadas_e_id_fuera_de_los_campos(self):
        doc = Mock(id="a", exists=True)
        doc.to_dict.return_value = DATOS
        self.hilos.order_by.return_value.stream.return_value = [doc]
        hilo = self.hilos.document.return_value
        hilo.get.return_value = doc
        respuestas = hilo.collection.return_value
        respuestas.order_by.return_value.stream.return_value = []
        self.assertEqual(repo.listar(), [repo.obtener("a")])
        self.hilos.order_by.assert_called_once_with("creado_en", direction="DESCENDING")
        self.assertEqual(repo.obtener("a")["id"], "a")
        self.assertEqual(repo.respuestas("a"), [])
        respuestas.order_by.assert_called_once_with("creada_en")
        doc.exists = False
        self.assertIsNone(repo.obtener("a"))

    def test_actualizacion_y_subcoleccion_en_misma_transaccion(self):
        hilo = self.hilos.document.return_value
        hilo.get.return_value.to_dict.return_value = {"total_respuestas": 2}
        tx = self.db.transaction.return_value
        # Se ejecuta el cuerpo de la transacción con un cliente simulado, sin red.
        sdk = SimpleNamespace(transactional=lambda funcion: funcion)
        with patch.dict(sys.modules, {"google.cloud.firestore": sdk}):
            rid = repo.responder("a", "Carlos", "He llamado al ayuntamiento.", [])
        hilo.get.assert_called_once_with(transaction=tx)
        hilo.collection.assert_called_once_with("respuestas")
        hilo.collection.return_value.document.assert_called_once_with(rid)
        self.assertEqual(tx.update.call_args.args[1]["total_respuestas"], 3)
        self.assertEqual(tx.create.call_args.args[1]["autor"], "Carlos")
