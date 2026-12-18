"""SmartLib - Library Management System settings."""
import os
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path):
    """Read KEY=VALUE lines from .env (never committed) into the environment."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(BASE_DIR / ".env")

# Secrets and debug come from the environment in production.
SECRET_KEY = os.environ.get(
    "SMARTLIB_SECRET_KEY",
    "dev-only-change-me-7f3c9a1e2b8d4c6f9e0a1b2c3d4e5f60",
)
DEBUG = os.environ.get("SMARTLIB_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("SMARTLIB_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "core",
    "accounts",
    "catalogue",
    "circulation",
    "finance",
    "stockaudit",
    "digital",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.app_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# SQLite for local use. Set SMARTLIB_DB_NAME (and user/password/host) to use PostgreSQL in production.
if os.environ.get("SMARTLIB_DB_NAME"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["SMARTLIB_DB_NAME"],
            "USER": os.environ.get("SMARTLIB_DB_USER", ""),
            "PASSWORD": os.environ.get("SMARTLIB_DB_PASSWORD", ""),
            "HOST": os.environ.get("SMARTLIB_DB_HOST", "localhost"),
            "PORT": os.environ.get("SMARTLIB_DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# WhiteNoise serves CSS/JS/fonts in production when installed (requirements-prod.txt).
try:
    import whitenoise  # noqa: F401

    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
    }
except ImportError:
    pass
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Stay signed in: the session lasts 30 days and is renewed on every visit,
# so active users are never asked to log in again. Signing out ends it.
SESSION_COOKIE_AGE = 60 * 60 * 24 * 30
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_SAMESITE = "Lax"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"

# Emails (due alerts). With SMARTLIB_EMAIL_USER and SMARTLIB_EMAIL_PASSWORD set (e.g. a Gmail
# address and its 16-letter App Password) real emails are sent; otherwise they print to the console.
EMAIL_HOST_USER = os.environ.get("SMARTLIB_EMAIL_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("SMARTLIB_EMAIL_PASSWORD", "")
EMAIL_HOST = os.environ.get("SMARTLIB_EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.environ.get("SMARTLIB_EMAIL_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 10
EMAIL_BACKEND = os.environ.get(
    "SMARTLIB_EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD
    else "django.core.mail.backends.console.EmailBackend",
)
DEFAULT_FROM_EMAIL = os.environ.get("SMARTLIB_EMAIL_FROM") or (
    f"SmartLib Library <{EMAIL_HOST_USER}>" if EMAIL_HOST_USER else "SmartLib Library <library@smartlib.local>")

# Library rules per role: loan days, books allowed at once, fine per late day (Rs).
LOAN_RULES = {
    "STUDENT": {"loan_days": 14, "max_books": 4, "fine_per_day": Decimal("2.00")},
    "STAFF": {"loan_days": 30, "max_books": 10, "fine_per_day": Decimal("1.00")},
    "LIBRARIAN": {"loan_days": 30, "max_books": 10, "fine_per_day": Decimal("0.00")},
}
# Members owing more than this cannot borrow until they pay.
FINE_BLOCK_LIMIT = Decimal("100.00")
# Send a "due soon" alert this many days before the due date.
DUE_SOON_DAYS = 2

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = os.environ.get("SMARTLIB_SSL_REDIRECT", "1") == "1"
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
