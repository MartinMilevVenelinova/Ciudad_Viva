"""Conexiones compartidas de Firebase Admin. La demo no necesita credenciales."""

from threading import Lock

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

_inicio = Lock()


def _aplicacion():
    import firebase_admin
    from firebase_admin import credentials

    # Dos visitas simultáneas podrían intentar inicializar la misma aplicación.
    with _inicio:
        try:
            return firebase_admin.get_app()
        except ValueError:
            ruta = settings.FIREBASE_CREDENTIALS
            # Sin fichero explícito, el SDK busca Application Default Credentials.
            credencial = credentials.Certificate(str(ruta)) if ruta else None
            return firebase_admin.initialize_app(credencial)


def cliente_firestore():
    from firebase_admin import firestore

    return firestore.client(app=_aplicacion())


def bucket():
    from firebase_admin import storage

    nombre = settings.FIREBASE_STORAGE_BUCKET
    if not nombre or "://" in nombre or "/" in nombre:
        raise ImproperlyConfigured("Indica FIREBASE_STORAGE_BUCKET sin gs:// ni rutas.")
    return storage.bucket(name=nombre, app=_aplicacion())
