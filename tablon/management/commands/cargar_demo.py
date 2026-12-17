"""Seis conversaciones ficticias, exclusivamente para probar la aplicación local."""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from tablon import repositorio as repo
from tablon.dominio import SIGUIENTE

# Clave, temática, tipo, antigüedad (min), barrio, autor, título, texto,
# estado final, resumen y mensajes. Las ilustraciones solo adornan las tarjetas.
EJEMPLOS = [
    ("farola", "obras", "incidencia", 12, "Chamberí", "Laura Martín",
     "Farola apagada en la plaza de Olavide",
     "La farola junto a los bancos de la entrada sur lleva tres noches sin luz. Al anochecer apenas se ven los escalones.",
     "abierto", "", [("Diego", "También la vi apagada ayer. Es la que está al lado del quiosco."),
                     ("Nora", "He apuntado el número de la farola para dar el aviso.")]),
    ("mercado", "cultura", "anuncio", 48, "Malasaña", "Sofía Vega",
     "Mercadillo de primavera en la plaza",
     "El sábado llenaremos la plaza del Dos de Mayo de flores, libros y artesanía local. Nos vemos de 10 a 14 h.",
     "abierto", "", [("Irene", "¿Habrá puesto de intercambio de libros?"),
                     ("Sofía Vega", "Sí, estaremos junto a la fuente. Puedes traer hasta tres."),
                     ("Maite", "¡Me apunto! Tengo cuentos infantiles para compartir.")]),
    ("bici", "trafico", "noticia", 130, "Arganzuela", "Dani Ruiz",
     "Mejoras en el carril bici de Madrid Río",
     "Han empezado a pintar el tramo junto al puente de Toledo. Hay un desvío señalizado mientras terminan las obras.",
     "progreso", "", [("Leo", "El desvío pasa por el paseo de la Chopera y añade unos cinco minutos.")]),
    ("reciclar", "limpieza", "incidencia", 290, "Retiro", "Nadia López",
     "Contenedores llenos en la calle Ibiza",
     "Los contenedores de reciclaje junto al mercado llevan dos días llenos. Hay cartones en la acera.",
     "solucionado", "El equipo de limpieza ha vaciado los contenedores y retirado los cartones.",
     [("Mar", "He avisado al servicio municipal de recogida.")]),
    ("perro", "seguridad", "anuncio", 450, "La Latina", "Álex Silva",
     "Buscamos a la familia de este perrito",
     "Un perro con collar rojo espera con nosotros en el parque de la Cornisa. Lo hemos llevado a leer el microchip.",
     "progreso", "", [("Olga", "Gracias por quedarte con él. Voy a preguntar en el barrio.")]),
    ("biblioteca", "avisos", "noticia", 1500, "Vallecas", "Lucía Santos",
     "Nuevo horario de la biblioteca",
     "Desde este lunes se podrá estudiar hasta las nueve de la noche entre semana. Los sábados seguirá abriendo por la mañana.",
     "abierto", "", []),
]


class Command(BaseCommand):
    help = "Añade ejemplos en una demo vacía. Nunca escribe en Firebase."

    def handle(self, *args, **options):
        if not settings.MODO_DEMO:
            raise CommandError("Los ejemplos solo se pueden cargar en la demo local.")
        if repo.listar():
            self.stdout.write("Se conservan los hilos existentes.")
            return
        ahora = timezone.now()
        for clave, tema, tipo, minutos, barrio, autor, titulo, texto, estado, resumen, mensajes in EJEMPLOS:
            id = "ejemplo-" + clave
            repo.crear(id, {"tematica_id": tema, "tipo": tipo, "barrio": barrio,
                            "titulo": titulo, "autor": autor, "descripcion": texto}, [])
            for nombre, mensaje in mensajes:
                repo.responder(id, nombre, mensaje, [])
            actual = "abierto"
            while actual != estado:
                actual = SIGUIENTE[actual]
                repo.cambiar_estado(id, autor, actual, resumen)
            # Horas distintas para practicar el orden, sin alterar el reloj del sistema.
            with repo._demo(escribir=True) as db:
                fecha = ahora - timedelta(minutes=minutos)
                db["hilos"][id]["creado_en"] = fecha
                for respuesta in db["respuestas"].get(id, {}).values():
                    fecha += timedelta(minutes=2)
                    respuesta["creada_en"] = fecha
                db["hilos"][id]["actualizado_en"] = fecha
        self.stdout.write(self.style.SUCCESS("Se han creado seis hilos de ejemplo."))
