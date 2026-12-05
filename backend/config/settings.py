from typing import Any

from config.env import BACKEND_DIR, env

SECRET_KEY = env.django_secret_key
DEBUG = env.django_debug
ALLOWED_HOSTS = env.django_allowed_hosts

# Render terminates TLS at its proxy and forwards plain HTTP with this header. No
# SECURE_SSL_REDIRECT: Render already redirects HTTP to HTTPS, and its health check is plain HTTP.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "trips",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",  # before CommonMiddleware, per its docs
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Stateless by design (docs/plan.md): no models. SQLite holds only the cache-fallback table,
# created with `python manage.py createcachetable`.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BACKEND_DIR / "db.sqlite3",
    }
}

DATABASE_CACHE_TABLE = "safehaul_cache"
DATABASE_CACHE_MAX_ENTRIES = 20_000
REDIS_SOCKET_TIMEOUT_S = 2


def build_caches(redis_url: str | None) -> dict[str, dict[str, Any]]:
    """Redis when configured, else the database cache (NF-8, docs/plan.md section 3)."""
    if redis_url:
        return {
            "default": {
                "BACKEND": "django_redis.cache.RedisCache",
                "LOCATION": redis_url,
                "OPTIONS": {
                    # A Redis outage only skips the cache; requests still succeed.
                    "IGNORE_EXCEPTIONS": True,
                    "SOCKET_CONNECT_TIMEOUT": REDIS_SOCKET_TIMEOUT_S,
                    "SOCKET_TIMEOUT": REDIS_SOCKET_TIMEOUT_S,
                },
            }
        }
    return {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": DATABASE_CACHE_TABLE,
            # Django's default of 300 entries culls a third of the table when exceeded; one
            # heatmap caches ~3 weather days per cell (up to ~900), which would evict the
            # plan inputs it was built from.
            "OPTIONS": {"MAX_ENTRIES": DATABASE_CACHE_MAX_ENTRIES},
        }
    }


CACHES = build_caches(env.redis_url)

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
USE_I18N = False

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    # No django.contrib.auth installed, so there is no AnonymousUser to fall back to.
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "trips.api.errors.exception_handler",
}

CORS_ALLOWED_ORIGINS = env.cors_allowed_origins

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    # Django's own default config also logs "django" records; without this, runserver
    # prints each request line twice (once from Django's handler, once from root).
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        # httpx logs every request URL at INFO, and HERE URLs carry the API key.
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
