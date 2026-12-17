"""Ciudad Viva. La única base de datos de la aplicación desplegada es Firestore."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
EN_RENDER = bool(os.getenv("RENDER_EXTERNAL_HOSTNAME"))
DEBUG = os.getenv("DEBUG", "0" if EN_RENDER else "1") == "1"
MODO_DEMO = os.getenv("MODO_DEMO", "1" if DEBUG else "0") == "1"
DEMO_DIR = BASE_DIR / ".demo"
FIREBASE_CREDENTIALS = os.getenv("FIREBASE_CREDENTIALS", "")
if FIREBASE_CREDENTIALS:
    FIREBASE_CREDENTIALS = str(BASE_DIR / FIREBASE_CREDENTIALS)
FIREBASE_STORAGE_BUCKET = os.getenv("FIREBASE_STORAGE_BUCKET", "")
# Alternativa explícita para la práctica sin facturación. Storage tiene prioridad.
ADJUNTOS_FIRESTORE = os.getenv("ADJUNTOS_FIRESTORE") == "1"
SECRET_KEY = os.getenv("SECRET_KEY") or (get_random_secret_key() if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Define SECRET_KEY en el entorno de producción.")
if EN_RENDER and (MODO_DEMO or DEBUG):
    raise ImproperlyConfigured("En Render desactiva MODO_DEMO y DEBUG.")
if not DEBUG and not (FIREBASE_STORAGE_BUCKET or ADJUNTOS_FIRESTORE):
    raise ImproperlyConfigured("Configura Firebase Storage o activa ADJUNTOS_FIRESTORE.")

ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
if EN_RENDER:
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SECURE = True
    # Sin comprometer subdominios ajenos ni solicitar una precarga global.
    SECURE_HSTS_SECONDS = 3600

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "django.contrib.messages",
    "tablon",
]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]
if not DEBUG:
    MIDDLEWARE.append("whitenoise.middleware.WhiteNoiseMiddleware")
MIDDLEWARE += [
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
# Los avisos temporales se firman en una cookie, sin tablas de sesiones.
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.messages.context_processors.messages",
        "tablon.views.contexto",
    ]},
}]
LANGUAGE_CODE = "es"
TIME_ZONE = "Europe/Madrid"
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
