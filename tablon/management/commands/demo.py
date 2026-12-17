"""Arranque desde el acceso de Windows o mediante python manage.py demo."""
import webbrowser
from secrets import token_urlsafe
from threading import Timer

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Abre la demo local en el navegador de este equipo."

    def add_arguments(self, parser):
        parser.add_argument("--sin-navegador", action="store_true")

    def handle(self, *args, **options):
        if not settings.MODO_DEMO or not settings.DEBUG:
            raise CommandError("Este comando solo se ejecuta en modo demo local.")
        # Una clave estable conserva los marcadores tras cerrar la demo.
        entorno = settings.BASE_DIR / ".env"
        if not entorno.exists():
            clave = token_urlsafe(55)
            with entorno.open("x", encoding="utf-8") as salida:
                salida.write(f"SECRET_KEY={clave}\n")
            settings.SECRET_KEY = clave
        call_command("cargar_demo")
        if not options["sin_navegador"]:
            Timer(1.2, webbrowser.open, args=["http://127.0.0.1:8026/"]).start()
        call_command("runserver", "127.0.0.1:8026", use_reloader=False)
