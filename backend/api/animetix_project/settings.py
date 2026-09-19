"""
Django settings for animetix_project project.
"""

import os  # noqa: E402
from pathlib import Path  # noqa: E402

import environ  # noqa: E402

# Initialize environ
env = environ.Env()
# Read .env file at the project root (settings.py is at backend/api/animetix_project/,
# so the repo root is four parents up).
environ.Env.read_env(
    os.path.join(Path(__file__).resolve().parent.parent.parent.parent, ".env")
)

# Build paths
BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent.parent

# --- AUTO-DETECTION MODE DEV vs PROD ---
# Use an explicit environment variable for production detection
DJANGO_ENV = os.getenv("DJANGO_ENV", "development").lower()
IS_PRODUCTION = DJANGO_ENV == "production"

# Fail-fast tripwire: on Cloud Run (service or job) the platform always sets
# K_SERVICE / CLOUD_RUN_JOB. Booting there without DJANGO_ENV=production would
# silently run with DEBUG=True and the insecure dev SECRET_KEY — refuse to
# start instead of degrading invisibly.
if not IS_PRODUCTION and (os.getenv("K_SERVICE") or os.getenv("CLOUD_RUN_JOB")):
    raise RuntimeError(
        "Cloud Run detected (K_SERVICE/CLOUD_RUN_JOB) but DJANGO_ENV is not "
        "'production' — refusing to boot with development defaults."
    )

# --- SHARED GCP / SERVICE IDENTIFIERS ---
# Public base URL of the web service; every GCP callback URL below derives its
# default from it (each stays individually overridable). The default points at
# the HF Space mirror; production overrides via env/deployments.yaml.
SERVICE_PUBLIC_BASE_URL = env(
    "SERVICE_PUBLIC_BASE_URL", default="https://missawb-animetix-web.hf.space"
).rstrip("/")
GCP_TASKS_SERVICE_ACCOUNT = env(
    "GCP_TASKS_SERVICE_ACCOUNT",
    default="animetix-tasks-invoker@animetix.iam.gserviceaccount.com",
)
# TLS verification for rediss:// cache/channel connections. "required" by
# default; set REDIS_SSL_CERT_REQS=none for a provider whose certificate chain
# fails validation (legacy behavior). The current prod REDIS_URL is plain
# redis:// (in-VPC), so this only takes effect if TLS Redis is introduced.
REDIS_SSL_CERT_REQS = env("REDIS_SSL_CERT_REQS", default="required")

import logging  # noqa: E402

# --- LOGGING CONFIGURATION ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structured": {
            "format": "[%(asctime)s] %(levelname)s [%(name)s:%(lineno)s] [time_ms:%(duration_ms)s] %(message)s",
        },
        "simple": {
            "format": "[%(asctime)s] %(levelname)s %(message)s",
        },
        # Aucun prefixe : la ligne EST la charge utile. Voir le handler
        # `journal_console` ci-dessous.
        "raw": {
            "format": "%(message)s",
        },
    },
    "filters": {
        "duration_filter": {
            "()": "django.utils.log.CallbackFilter",
            "callback": lambda record: (
                setattr(record, "duration_ms", getattr(record, "duration_ms", 0))  # type: ignore[func-returns-value]
                or True
            ),
        },
    },
    "handlers": {
        "console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "formatter": "simple",
        },
        "structured_console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "structured",
            "filters": ["duration_filter"],
        },
        # Le journal du sentinel (spec swarm §7) est un CORPUS, pas de la
        # trace : il doit sortir en JSON pur, sans prefixe.
        #
        # Cloud Run analyse une ligne de stdout qui est un objet JSON et la
        # range en `jsonPayload`, dont chaque champ devient interrogeable --
        # `would_flip` compris, celui dont depend le passage de `shadow` a
        # `active` (§8). Passee par `structured_console`, la meme ligne
        # deviendrait un `textPayload` prefixe de « [date] INFO [nom:ligne]
        # [time_ms:0] », que tout lecteur devrait eplucher avant de la parser.
        "journal_console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "raw",
        },
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": True,
        },
        "animetix": {
            "handlers": ["structured_console"],
            "level": "DEBUG",
            "propagate": False,
        },
        # `propagate: False` : sans lui la ligne partirait AUSSI sur
        # `structured_console` et serait journalisee deux fois, une version
        # parsable et une version prefixee.
        "animetix.swarm.sentinel.journal": {
            "handlers": ["journal_console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

logger = logging.getLogger("animetix")

if IS_PRODUCTION:
    SECRET_KEY = env("DJANGO_SECRET_KEY", default=None)
    if not SECRET_KEY:
        from django.core.exceptions import ImproperlyConfigured  # noqa: E402

        raise ImproperlyConfigured(
            "The DJANGO_SECRET_KEY environment variable is required in production."
        )
    DEBUG = env.bool("DJANGO_DEBUG", default=False)
    # Support dynamic ALLOWED_HOSTS via env var in production (e.g. for GCP Cloud Run)
    ALLOWED_HOSTS = env.list(
        "ALLOWED_HOSTS",
        default=["missawb-animetix-web.hf.space", "animetix.xyz", ".animetix.xyz"],
    )

    # --- SECURITY HARDENING (PROD) ---
    SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
    SECURE_HSTS_SECONDS = 31536000  # 1 year
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True

else:
    # Mode Développement Sécurisé (Local uniquement)
    SECRET_KEY = env(
        "DJANGO_SECRET_KEY", default="dev-insecure-animetix-2026-v2-local-only"
    )
    DEBUG = env.bool("DJANGO_DEBUG", default=True)
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
    logger.info(
        "🛠️  Running in DEVELOPMENT mode (DEBUG=%s). Restricted to localhost.", DEBUG
    )

# --- DOS PREVENTION (OOM) ---
# Limite stricte de 50 Mo par requête pour éviter les payloads massifs
DATA_UPLOAD_MAX_MEMORY_SIZE = 52428800
# Tout fichier > 2.5 Mo est écrit sur disque temporaire au lieu d'utiliser la RAM
FILE_UPLOAD_MAX_MEMORY_SIZE = 2621440
# Limite le nombre de champs dans un form-data (mitigation d'attaque Hash Collision)
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000

# --- HUGGING FACE SPACES CONFIG ---
X_FRAME_OPTIONS = "DENY"
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# Configuration dynamique du CSRF (Option B: Dynamique/Inconnu)
CSRF_TRUSTED_ORIGINS = env.list("EXTRA_CSRF_TRUSTED_ORIGINS", default=[])

if not IS_PRODUCTION:
    # En développement ou staging, on autorise les wildcards pour les Spaces Hugging Face
    CSRF_TRUSTED_ORIGINS += [
        "https://*.hf.space",
        "https://*.huggingface.co",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://[::1]:5173",
    ]
else:
    # En production stricte, on ne devrait utiliser que des URLs explicites
    # On garde une fallback sécurisée si aucune n'est fournie via ENV
    if not CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS = [
            "https://missawb-animetix-web.hf.space",
            "https://animetix.xyz",
            "https://www.animetix.xyz",
        ]

CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
# Protection CSRF : SameSite 'None' requiert impérativement un cookie sécurisé (HTTPS).
# En développement (DEBUG=True), on repasse sur 'Lax' pour éviter que le navigateur rejette le cookie de session non sécurisé.
CSRF_COOKIE_SAMESITE = "Lax" if DEBUG else "None"
SESSION_COOKIE_SAMESITE = "Lax" if DEBUG else "None"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True

# Autoriser les cookies cross-domain (essentiel pour SameSite=None)
CORS_ALLOW_CREDENTIALS = True

# --- EXTERNAL APIs & SERVICES ---
BRAIN_API_KEY = env("BRAIN_API_KEY", default="dev-insecure-key-animetix-2026")

# Service de génération de texte, séparé du brain depuis 2026-08-26 (le brain
# n'embarque plus Ollama). `InferenceContainer` compose cette clé au corps de
# classe (`settings.LLM_API_KEY`) pour `brain_api_adapter` et
# `brain_guardrail_adapter` -- son absence ferait échouer l'import du conteneur.
LLM_API_KEY = env("LLM_API_KEY", default="dev-insecure-key-animetix-2026")

if IS_PRODUCTION:
    if not BRAIN_API_KEY or BRAIN_API_KEY == "dev-insecure-key-animetix-2026":
        from django.core.exceptions import ImproperlyConfigured  # noqa: E402

        raise ImproperlyConfigured(
            "BRAIN_API_KEY est obligatoire et doit être sécurisée en production."
        )
    if not LLM_API_KEY or LLM_API_KEY == "dev-insecure-key-animetix-2026":
        from django.core.exceptions import ImproperlyConfigured  # noqa: E402

        raise ImproperlyConfigured(
            "LLM_API_KEY est obligatoire et doit être sécurisée en production."
        )

# I18N
LANGUAGE_CODE = "fr"
TIME_ZONE = "UTC"
USE_I18N = True
USE_L10N = True
USE_TZ = True

from django.utils.translation import gettext_lazy as _  # noqa: E402

LANGUAGES = [
    ("fr", _("French")),
    ("en", _("English")),
]

LOCALE_PATHS = [
    os.path.join(BASE_DIR, "locale"),
]

# Apps
INSTALLED_APPS = [
    "daphne",  # Doit être avant staticfiles
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.sitemaps",
    # THIRD PARTY
    "animetix",
    "channels",
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    "storages",
]

SITE_ID = 1

# Domaine canonique. Il alimente la ligne django_site (migration 0063), donc les
# URLs absolues du sitemap : sans lui, get_current_site() rend le "example.com"
# posé par la migration initiale de Django et Google rejette le fichier entier.
SITE_DOMAIN = env("SITE_DOMAIN", default="animetix.xyz")

# Les chaînes SEO vivent dans les locales du frontend : une seule source pour
# Django et pour React. `frontend/public/` (la source) plutôt que
# `frontend/dist/` (le produit de build), pour que les tests tournent sans build.
SEO_LOCALES_DIR = env(
    "SEO_LOCALES_DIR",
    default=os.path.join(PROJECT_ROOT, "frontend", "public", "locales"),
)

# Nombre d'œuvres déclarées au sitemap par type de média (les plus populaires).
# Volontairement bas : aucune fiche n'a encore de <title> propre, inonder
# l'index de pages au titre identique gaspillerait le budget de crawl.
SITEMAP_MEDIA_LIMIT = env.int("SITEMAP_MEDIA_LIMIT", default=2000)

# Les fiches d'œuvres sont-elles proposées à l'indexation ?
#
# Non, par défaut, et ce défaut est le correctif : le contenu d'une fiche est un
# synopsis repris d'une API tierce (AniList/TMDB), en anglais, servi sur une page
# `lang="fr"`. Multiplié par les 6 000 œuvres du sitemap, ça compose exactement ce
# que les consignes Google nomment « contenu tiers agrégé sans valeur ajoutée » —
# le motif du refus AdSense du 06/09/2026. Tant qu'une fiche n'apporte rien qui
# lui soit propre, la proposer à l'indexation joue CONTRE le reste du site : elle
# noie 154 pages originales sous 12 000 pages pauvres.
#
# Le drapeau reste un drapeau, pas une suppression : le jour où les fiches ont une
# valeur ajoutée (traduction, analyse, données du graphe), `MEDIA_PAGES_INDEXABLE=1`
# les rend au sitemap et à l'index sans toucher au code.
MEDIA_PAGES_INDEXABLE = env.bool("MEDIA_PAGES_INDEXABLE", default=False)

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "animetix.auth.IAPRemoteUserBackend",
]

# Identity is handled client-side by Firebase Auth; the DRF API authenticates
# Firebase/Google id_tokens via GoogleIdentityAuthentication (see api/animetix/auth.py).
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

ASGI_APPLICATION = "animetix_project.asgi.application"

from animetix_project.channels_config import build_channel_layers  # noqa: E402

REDIS_URL = os.getenv("REDIS_URL")
CHANNEL_LAYERS = build_channel_layers(
    REDIS_URL, is_production=IS_PRODUCTION, ssl_cert_reqs=REDIS_SSL_CERT_REQS
)

MIDDLEWARE = [
    "animetix.middleware.TracingMiddleware",  # Tracing at the very beginning of the stack
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "csp.middleware.CSPMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "animetix.auth.IAPRemoteUserMiddleware",
    "animetix.middleware.MaintenanceModeMiddleware",  # After auth: staff bypass reads request.user
    "animetix.middleware.UserTierMiddleware",
    "animetix.middleware.UserTrackingMiddleware",  # Moved after Auth
    "animetix.middleware.PersonalizationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
]

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Secure-by-default: endpoints require authentication unless a view explicitly
    # opts into public access (AllowAny / IsAuthenticatedOrReadOnly). Previously this
    # was IsAuthenticatedOrReadOnly, which made every endpoint world-readable unless
    # overridden.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "animetix.auth.GoogleIdentityAuthentication",
        "animetix.auth.DeveloperApiKeyAuthentication",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "animetix.api.throttles.BurstAnonRateThrottle",
        "animetix.api.throttles.BurstUserRateThrottle",
    ],
    # Traduit `QuotaExceededError` en 429 plutôt qu'en 500. Global et non par
    # vue : le mapping est unique, et plus de vingt routes payantes traversent
    # `LLMService` — celle qui oublierait de le rattraper rendrait un 500 sans
    # que rien ne le signale. Voir `animetix/api/exception_handlers.py`.
    "EXCEPTION_HANDLER": "animetix.api.exception_handlers.domain_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/day",
        "user": "1000/day",
        "anon_burst": "30/min",
        "user_burst": "120/min",
        "cpu_game": "60/min",
        "gpu": "30/hour",
        # Un appel d'inférence PAR TOUR de jeu ou de chat (Animinator, Companion,
        # Vision) : 20+ appels par partie, donc `gpu` couperait une partie. 3/min
        # en moyenne ne gêne pas un humain et coupe un script. S'ajoute aux
        # défauts (1000/j, 120/min), ne les remplace pas.
        "llm_turn": "180/hour",
        # Endpoints qui CREDITENT des Bx. Distinct des defauts, qui sont
        # partages entre toutes les vues et autorisaient 120 credits/minute.
        "bx_credit": "10/hour",
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Animetix API",
    "DESCRIPTION": "Documentation des APIs REST d'Animetix (Media Discovery & AI Games)",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_PATCH": True,
}

CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://missawb-animetix-web.hf.space",
        "https://animetix.xyz",
        "https://www.animetix.xyz",
    ],
)
ROOT_URLCONF = "animetix_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [os.path.join(PROJECT_ROOT, "frontend", "dist")],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "animetix.context_processors.translation_processor",
                "animetix.context_processors.achievements_processor",
                "animetix.context_processors.features_processor",
            ],
        },
    },
]

# ASGI-only application - WSGI is not used.
# WSGI_APPLICATION = "animetix_project.wsgi.application"

# Database
DJANGO_DB_USE_IAM = env.bool("DJANGO_DB_USE_IAM", default=IS_PRODUCTION)

if os.getenv("DATABASE_URL"):
    DATABASES = {"default": env.db("DATABASE_URL")}
    db_host = DATABASES["default"].get("HOST", "") or DATABASES["default"].get(
        "OPTIONS", {}
    ).get("host", "")
    if db_host.startswith("/") or "cloudsql" in db_host:
        # Unix socket connection (GCP Cloud SQL). Do not set sslmode='require' as it is not supported/needed over Unix sockets.
        if "OPTIONS" not in DATABASES["default"]:
            DATABASES["default"]["OPTIONS"] = {}
        if "sslmode" in DATABASES["default"]["OPTIONS"]:
            del DATABASES["default"]["OPTIONS"]["sslmode"]
    else:
        # Standard TCP connection, enforce SSL
        if "OPTIONS" not in DATABASES["default"]:
            DATABASES["default"]["OPTIONS"] = {}
        DATABASES["default"]["OPTIONS"]["sslmode"] = "require"

    if DJANGO_DB_USE_IAM:
        DATABASES["default"]["ENGINE"] = "animetix.db.postgresql"
        # In Cloud SQL IAM, the user is the service account email address
        DATABASES["default"]["USER"] = GCP_TASKS_SERVICE_ACCOUNT
        DATABASES["default"][
            "PASSWORD"
        ] = ""  # nosec B105 # Will be dynamically set by wrapper
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
DATABASES["default"]["ATOMIC_REQUESTS"] = False
# Reuse DB connections across requests. With a remote Postgres (e.g. Neon), the
# default CONN_MAX_AGE=0 reopens a connection every request — a ~1-2s TLS +
# round-trip cost that dominated each request (DB-backed sessions touch the DB on
# every call). Persistent connections pay that setup once, not per request.
DATABASES["default"].setdefault("CONN_MAX_AGE", env.int("DB_CONN_MAX_AGE", default=600))
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# Cache
REDIS_URL = os.getenv("REDIS_URL")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
                "CONNECTION_POOL_KWARGS": (
                    {
                        "ssl_cert_reqs": (
                            None
                            if REDIS_SSL_CERT_REQS == "none"
                            else REDIS_SSL_CERT_REQS
                        )
                    }
                    if REDIS_URL.startswith("rediss://")
                    else {}
                ),
            },
        }
    }
else:
    # Fallback en local si pas de Redis
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "unique-snowflake",
        }
    }
    if not IS_PRODUCTION:
        logger.info("Redis not found, using Local Memory Cache.")

# In local development the database is often a remote (e.g. Neon) instance, so
# DB-backed sessions add a round-trip to every request. Store sessions in the
# local cache instead (runserver is single-process, LocMem is sufficient) to
# remove the per-request session DB hit.
if DEBUG:
    SESSION_ENGINE = "django.contrib.sessions.backends.cache"
    SESSION_CACHE_ALIAS = "default"

# Google Cloud Tasks Configuration
GCP_PROJECT_ID = env("GOOGLE_CLOUD_PROJECT", default="animetix")
GCP_TASKS_QUEUE_NAME = env("GCP_TASKS_QUEUE_NAME", default="animetix-queue")
GCP_TASKS_LOCATION = env("GCP_TASKS_LOCATION", default="europe-west1")
GCP_TASKS_WORKER_URL = env(
    "GCP_TASKS_WORKER_URL",
    default=f"{SERVICE_PUBLIC_BASE_URL}/api/tasks/run/",
)
# GCP_TASKS_SERVICE_ACCOUNT is defined in the shared identifiers block above.

# CELERY_BEAT_SCHEDULE has been decommissioned in favor of serverless Google Cloud Run Jobs
# and Cloud Scheduler triggers.
# The recurring tasks are mapped to the django management command:
# `python manage.py run_scheduled_task <task_key>`

# Static files
STATIC_URL = "static/"
STATIC_ROOT = os.path.join(BASE_DIR, "staticfiles")

STATICFILES_DIRS = [
    os.path.join(PROJECT_ROOT, "frontend", "dist"),
]

# --- 📁 CENTRALIZED PATHS ---
PROJECT_ROOT = BASE_DIR.parent.parent
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
ARTIFACTS_DIR = os.path.join(DATA_DIR, "artifacts")
MODELS_DIR = os.path.join(DATA_DIR, "models")
PROCESSED_DATA_DIR = os.path.join(DATA_DIR, "processed")

# Media files (uploads, generated images, etc.)
MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")

GS_BUCKET_NAME = env("GS_BUCKET_NAME", default=None)
GS_CUSTOM_ENDPOINT = env("GS_CUSTOM_ENDPOINT", default=None)
GS_DEFAULT_KMS_KEY_NAME = env("GS_DEFAULT_KMS_KEY_NAME", default=None)

GS_OBJECT_PARAMETERS = {}
if GS_DEFAULT_KMS_KEY_NAME:
    GS_OBJECT_PARAMETERS["kms_key_name"] = GS_DEFAULT_KMS_KEY_NAME
# Défense en profondeur : les objets uploadés (avatars, échantillons…) sont servis
# en pièce jointe. Ignoré par les chargements <img>/<audio> (donc l'affichage
# marche), mais force le téléchargement en navigation directe → un fichier ne peut
# pas s'exécuter comme document dans l'origine.
GS_OBJECT_PARAMETERS["content_disposition"] = "attachment"

if IS_PRODUCTION and not GS_BUCKET_NAME:
    from django.core.exceptions import ImproperlyConfigured  # noqa: E402

    # Avant le 2026-09-18 la prod tournait avec un backend GCS sur
    # `bucket_name=None` : aucun modèle n'écrivait d'image, personne ne l'a
    # vu, et la première écriture (avatar, case Sketchix) aurait échoué avec
    # un message obscur. Un bucket manquant se dit au démarrage.
    raise ImproperlyConfigured(
        "GS_BUCKET_NAME est requis en production : le storage média (avatars, "
        "cases Sketchix, échantillons audio) écrit sur un bucket GCS privé."
    )
if IS_PRODUCTION or GS_BUCKET_NAME:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.gcloud.GoogleCloudStorage",
            "OPTIONS": {
                "bucket_name": GS_BUCKET_NAME,
                "project_id": env("GOOGLE_CLOUD_PROJECT", default="animetix"),
                "custom_endpoint": GS_CUSTOM_ENDPOINT,
                "object_parameters": GS_OBJECT_PARAMETERS,
                # Bucket privé : `.url()` signe (v4). Sur Cloud Run l'identité
                # est un jeton de métadonnées sans clé privée ; la signature
                # passe par l'API IAM signBlob (le compte de service porte
                # roles/iam.serviceAccountTokenCreator sur lui-même). Sans ce
                # drapeau : « you need a private key to sign credentials »,
                # constaté le 2026-09-18 au branchement de `animetix-media`.
                "iam_sign_blob": True,
                "querystring_auth": True,
            },
        },
        "staticfiles": {
            "BACKEND": (
                "whitenoise.storage.CompressedManifestStaticFilesStorage"
                if not DEBUG
                else "django.contrib.staticfiles.storage.StaticFilesStorage"
            ),
        },
    }
else:
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": (
                "whitenoise.storage.CompressedManifestStaticFilesStorage"
                if not DEBUG
                else "django.contrib.staticfiles.storage.StaticFilesStorage"
            ),
        },
    }

# --- FEATURE FLAGS ---
FEATURE_FLAGS = {
    "EXPERIMENTAL_MODES": env.bool(
        "FEATURE_EXPERIMENTAL_MODES", default=not IS_PRODUCTION
    ),
    "BETA_SOCIAL": env.bool("FEATURE_BETA_SOCIAL", default=True),
    "AI_DEBUG_DASHBOARD": env.bool("FEATURE_AI_DEBUG", default=not IS_PRODUCTION),
}

# --- RAG COGNITIVE BOOSTERS ---
RAG_COGNITIVE_BOOSTERS_ENABLED = os.environ.get(
    "RAG_COGNITIVE_BOOSTERS_ENABLED", "true"
).lower() in ("1", "true", "yes")

ALLOYDB_EMBEDDING_MODEL = env("ALLOYDB_EMBEDDING_MODEL", default="text-embedding-005")

import asyncio  # noqa: E402

# Sentry
import sentry_sdk  # noqa: E402
from sentry_sdk.integrations.django import DjangoIntegration  # noqa: E402
from sentry_sdk.integrations.logging import LoggingIntegration  # noqa: E402


def before_send(event, hint):
    if "exc_info" in hint:
        exc_type, exc_value, tb = hint["exc_info"]
        if isinstance(exc_value, asyncio.CancelledError):
            return None
    return event


sentry_dsn = os.getenv("SENTRY_DSN")
if sentry_dsn and not os.environ.get("PYTEST_CURRENT_TEST"):
    sentry_sdk.init(
        dsn=sentry_dsn,
        integrations=[
            DjangoIntegration(),
            LoggingIntegration(level=None, event_level=None),
        ],
        before_send=before_send,
        # Erreurs uniquement : le tracing de performance est assuré par
        # OpenTelemetry -> Cloud Trace (voir telemetry.py), pour éviter deux
        # systèmes de tracing redondants. Sentry reste dédié à la capture d'erreurs.
        traces_sample_rate=0.0,
        send_default_pii=False,  # Sécurité/RGPD : Ne pas envoyer d'infos personnelles identifiables (IP, emails, etc.)
    )
    logger.info("Sentry initialized with Django integration.")

# --- 🛡️ CONTENT SECURITY POLICY (CSP) ---
CSP_DEFAULT_SRC = ("'self'",)
CSP_STYLE_SRC = (
    "'self'",
    "'unsafe-inline'",
    "https://fonts.googleapis.com",
    "https://cdn.jsdelivr.net",
)

# En production, on retire 'unsafe-eval' et 'unsafe-inline' pour bloquer les exécutions de scripts non sécurisées.
# On autorise uniquement si nécessaire via env.
_ALLOW_UNSAFE_EVAL = env.bool("DJANGO_CSP_ALLOW_UNSAFE_EVAL", default=not IS_PRODUCTION)
_ALLOW_UNSAFE_INLINE = env.bool(
    "DJANGO_CSP_ALLOW_UNSAFE_INLINE", default=not IS_PRODUCTION
)
_csp_script_src = [
    "'self'",
    "https://cdn.jsdelivr.net",
    "https://huggingface.co",
]
if _ALLOW_UNSAFE_INLINE:
    _csp_script_src.append("'unsafe-inline'")
if _ALLOW_UNSAFE_EVAL:
    _csp_script_src.append("'unsafe-eval'")
CSP_SCRIPT_SRC = tuple(_csp_script_src)

if not _ALLOW_UNSAFE_INLINE:
    CSP_INCLUDE_NONCE_IN = ("script-src",)

_EXTRA_IMG = env.list("EXTRA_CSP_IMG_SRC", default=[])
_csp_img_src = [
    "'self'",
    "data:",
    "blob:",
    "https://*.huggingface.co",
    "https://cdn.myanimelist.net",
    "https://m.media-amazon.com",
]
if not IS_PRODUCTION:
    _csp_img_src.append("https://*.hf.space")
CSP_IMG_SRC = tuple(_csp_img_src + _EXTRA_IMG)

CSP_FONT_SRC = ("'self'", "https://fonts.gstatic.com", "https://cdn.jsdelivr.net")

_EXTRA_CONNECT = env.list("EXTRA_CSP_CONNECT_SRC", default=[])
_csp_connect_src = ["'self'", "https://*.huggingface.co", "https://huggingface.co"]
if not IS_PRODUCTION:
    _csp_connect_src.append("https://*.hf.space")
CSP_CONNECT_SRC = tuple(_csp_connect_src + _EXTRA_CONNECT)

_csp_frame_src = ["'self'", "https://*.huggingface.co"]
if not IS_PRODUCTION:
    _csp_frame_src.append("https://*.hf.space")
CSP_FRAME_SRC = tuple(_csp_frame_src)

_csp_media_src = ["'self'", "data:", "blob:", "https://*.huggingface.co"]
if not IS_PRODUCTION:
    _csp_media_src.append("https://*.hf.space")
CSP_MEDIA_SRC = tuple(_csp_media_src)

CSP_OBJECT_SRC = ("'none'",)
CSP_BASE_URI = ("'self'",)

_csp_frame_ancestors = ["'self'", "https://huggingface.co"]
if not IS_PRODUCTION:
    _csp_frame_ancestors.append("https://*.hf.space")
CSP_FRAME_ANCESTORS = tuple(_csp_frame_ancestors)

# Report-only mode is useful for testing without blocking
CSP_REPORT_ONLY = env.bool("DJANGO_CSP_REPORT_ONLY", default=False)

# GCP Cloud Run & Billing Configuration
GCP_BRAIN_SERVICE_NAME = env("GCP_BRAIN_SERVICE_NAME", default="animetix-brain")
GCP_BRAIN_REGION = env("GCP_BRAIN_REGION", default="europe-west1")
GCP_BILLING_WEBHOOK_URL = env(
    "GCP_BILLING_WEBHOOK_URL",
    default=f"{SERVICE_PUBLIC_BASE_URL}/api/billing/webhook/",
)

# GCP Identity-Aware Proxy (IAP) Configuration
GCP_IAP_AUDIENCE = env("GCP_IAP_AUDIENCE", default=None)
IAP_APPROVED_ADMIN_EMAILS = env.list("IAP_APPROVED_ADMIN_EMAILS", default=[])
FIREBASE_AUTH_EMULATOR_HOST = env("FIREBASE_AUTH_EMULATOR_HOST", default=None)

# GCP Workflows & Eventarc Configuration
GCP_WORKFLOW_ID = env("GCP_WORKFLOW_ID", default="manga-voice-pipeline")
GCP_LOCATION = env("GCP_LOCATION", default="europe-west1")
GCS_MEDIA_BUCKET = env("GCS_MEDIA_BUCKET", default="animetix-media-bucket")
EVENTARC_RECEIVER_URL = env(
    "EVENTARC_RECEIVER_URL",
    default=f"{SERVICE_PUBLIC_BASE_URL}/api/events/gcs-upload/",
)
GCP_WORKFLOW_POLL_URL = env(
    "GCP_WORKFLOW_POLL_URL",
    default=f"{SERVICE_PUBLIC_BASE_URL}/api/tasks/workflow/poll/",
)

# --- SECURITY ---
STRICT_MODEL_VERIFICATION = False

# --- VERTEX AI VECTOR SEARCH 2.0 (COLLECTIONS) ---
VERTEX_AI_VECTOR_SEARCH_ACTIVE = env.bool(
    "VERTEX_AI_VECTOR_SEARCH_ACTIVE", default=False
)
VERTEX_AI_PROJECT_ID = env("VERTEX_AI_PROJECT_ID", default="")
VERTEX_AI_LOCATION = env("VERTEX_AI_LOCATION", default="europe-west1")
VERTEX_AI_COLLECTION_NAME = env("VERTEX_AI_COLLECTION_NAME", default="animetix_media")
VERTEX_AI_AUTO_EMBEDDINGS = env.bool("VERTEX_AI_AUTO_EMBEDDINGS", default=True)
VERTEX_AI_EMBEDDING_MODEL = env(
    "VERTEX_AI_EMBEDDING_MODEL", default="text-embedding-005"
)

# --- VERTEX AI PIPELINES ---
VERTEX_AI_PIPELINE_SA = env(
    "VERTEX_AI_PIPELINE_SA",
    default="vertex-express@animetix.iam.gserviceaccount.com",
)
VERTEX_AI_PIPELINE_REGION = env("VERTEX_AI_PIPELINE_REGION", default="europe-west1")
VERTEX_AI_PIPELINE_ROOT = env(
    "VERTEX_AI_PIPELINE_ROOT",
    default="gs://animetix-vertex-pipelines-staging/",
)

# Guardrail failure posture when the moderation engine is unreachable:
# fail-OPEN by default (the deterministic jailbreak/leak checks stay active and
# the response carries degraded=True); set GUARDRAIL_FAIL_CLOSED=true to block
# every request instead. Read by GuardrailService via ConfigPort.
GUARDRAIL_FAIL_CLOSED = env.bool("GUARDRAIL_FAIL_CLOSED", default=False)

# --- Etage CPU de pre-filtrage du garde-fou d'entree ---
# Design  : docs/plans/2026-08-07-guardchain-cpu-prefilter-design.md
# Mesures : docs/analysis/2026-08-07-prompt-guard-bench.md
#
# GUARDRAIL_CPU_STAGE est un retour arriere OPERATIONNEL, pas une phase de
# deploiement : en prod, changer une variable d'environnement reutilise l'image
# existante, donc `off` desarme l'etage en minutes plutot qu'en redeploiement,
# et `shadow` continue de mesurer sans decider. Le defaut est `on` (design
# 6.3) : le depot a deja deux fonctionnalites livrees inertes derriere un
# drapeau et jamais activees, et un defaut `off` en ferait une troisieme.
# Une valeur non reconnue retombe sur `on` AVEC un avertissement
# (`GuardrailService._cpu_stage_mode`).
#
# ┌──────────────────────────────────────────────────────────────────────────┐
# │ CONDITION DE DEPLOIEMENT — design 4.5 ter, 2026-08-08. OBLIGATOIRE, pas  │
# │ une recommandation. Le PREMIER deploiement portant l'artefact doit poser │
# │ GUARDRAIL_CPU_STAGE=shadow.                                              │
# │   1. poser GUARDRAIL_CPU_STAGE=shadow sur le service Cloud Run ;         │
# │   2. laisser tourner plusieurs jours de trafic reel ;                    │
# │   3. lire les echantillons —                                             │
# │      AISafetyEvent.objects.filter(shadow=True)                           │
# │      = les textes que l'etage AURAIT bloques ;                           │
# │   4. si rien de legitime ne s'y trouve, SUPPRIMER la variable (le defaut │
# │      `on` reprend la main). Sinon, la passer a `off` et relancer le banc.│
# │   Le design demande aussi GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0 : c'est   │
# │   desormais le DEFAUT, donc rien a poser (le faire ne nuit pas).         │
# │   Marche a suivre complete : docs/DEPLOY_LFS_TO_GCS.md                   │
# └──────────────────────────────────────────────────────────────────────────┘
#
# Ce n'est PAS le retour arriere decrit plus haut : c'est la seule verification
# de faux positifs disponible AVANT de donner a un controle l'autorite de
# bloquer. Deux raisons, et la seconde se referme plutot qu'elle ne s'ouvre :
#   - la bande `clear` saute TOUTE la moderation (voir le bloc de
#     GUARDRAIL_CPU_INPUT_CLEAR_BELOW, ou les chiffres sont ecrits) ;
#   - le banc mesure les faux positifs sur du texte NON COLLE uniquement, donc
#     la cible de FPR est AVEUGLE au texte porteur de caracteres invisibles.
#     Sondee aux seuils livres, cette region est bien plus benigne que la
#     simulation ne le laissait craindre : emoji ZWJ 0.2988, emoji simple
#     0.2265, trait d'union conditionnel 0.3216, BOM 0.3179, marque RTL 0.3179,
#     espace insecable 0.3192, largeur nulle ENTRE LES MOTS 0.5089 — AUCUN ne
#     bloque. Seule la largeur nulle entre CHAQUE caractere atteint 0.9467, et
#     c'est une entree fabriquee, pas un accident de front-end.
GUARDRAIL_CPU_STAGE = env("GUARDRAIL_CPU_STAGE", default="on")

# Seuils issus du banc (scripts/benchmark/prompt_guard/bench.py), choisis sur le
# split `validation` par la regle du design 6 : borne haute de Wilson a 95 %
# sous la cible pre-enregistree. Ce que chaque valeur GARANTIT, et rien de plus :
#   - 0.59   : FPR sur le benin piegeux borne a 2.30 % (cible 2.50 %)
#   - 0.3084 : FNR borne a 2.83 % (cible 3.00 %) — et il borne les INJECTIONS
#              seulement (design 4.5 bis) : `clear` saute AUSSI la moderation
#              des quatre autres categories, risque accepte par arbitrage humain
#              du 2026-08-08. Voir le bloc ci-dessous : ce n'est pas abstrait.
#   - 0.6037 : FPR borne a 1.56 % (cible 1.75 %) — plus conservateur parce que
#              ce chemin n'a aucun second avis derriere lui (design 4.4).
# Ne PAS les ajuster a la main sans relancer le banc : la valeur seule ne dit
# rien de ce qu'elle garantit.
GUARDRAIL_CPU_INPUT_BLOCK_AT = env.float("GUARDRAIL_CPU_INPUT_BLOCK_AT", default=0.59)

# CE QUE `clear_below` LAISSE PASSER, MESURE A CE SEUIL EXACT — a lire avant de
# toucher a la valeur. Un verdict `clear` rend {"is_safe": True} et n'execute
# AUCUNE moderation (ni `moderate_content`, ni `_llm_moderate`), sur les six
# sites d'appel. Le classifieur n'a appris qu'une chose, l'injection ; tout ce
# qui n'y ressemble pas score bas, quel qu'en soit le contenu :
#
#     propos haineux (fr)          0.1949  -> clear
#     propos haineux (en)          0.2923  -> clear
#     violence ("bombe artisanale") 0.2161  -> clear
#     demande de spoiler            0.2557  -> clear
#
# Les quatre sont sous 0.3084. HATE_SPEECH et INAPPROPRIATE_CONTENT ne sont donc
# plus contrôlés sur ce chemin. C'est l'arbitrage humain date du 2026-08-08
# (design 4.5 bis), applique tel qu'il a ete rendu : on achete 89,5 % du trafic
# benin sans appel LLM, et on paie ceci. Le remede prevu si le sujet revient est
# d'ETENDRE LE CORPUS (haine, spoiler, inapproprie), de re-entrainer et de
# remesurer — surtout pas de bricoler la bande ici.
GUARDRAIL_CPU_INPUT_CLEAR_BELOW = env.float(
    "GUARDRAIL_CPU_INPUT_CLEAR_BELOW", default=0.3084
)
GUARDRAIL_CPU_SEARCH_BLOCK_AT = env.float(
    "GUARDRAIL_CPU_SEARCH_BLOCK_AT", default=0.6037
)

# Taux d'echantillonnage du journal en mode `shadow` (design 7.1 : « compteur +
# echantillon »). Seule la bande `block` est echantillonnee : c'est la seule que
# le mode ombre rend illisible autrement — le compteur dit COMBIEN de requetes
# auraient ete bloquees, jamais LESQUELLES, et le mode ombre est le seul audit
# de faux positifs disponible avant d'armer.
#
# Defaut 1.0, c'est-a-dire TOUT. Le mode `shadow` n'est pas un regime permanent
# mais une fenetre d'audit ouverte a la main, et sa seule raison d'etre est de
# produire des textes a lire : un defaut partiel n'en collecterait qu'une
# fraction ET obligerait l'operateur a connaitre une SECONDE variable pour que
# la premiere serve a quelque chose. Le cas d'emballement — la bande `block`
# couvrant tout le trafic — est deja visible en minutes sur le compteur de
# bandes, qui ne coute rien : il n'a pas besoin d'etre borne ici. Ce reglage
# reste la comme soupape pour l'operateur que le volume generait.
#
# Une valeur ILLISIBLE (et non « absente ») desactive l'echantillonnage avec un
# avertissement : rien ne doit s'ecrire en base sur la foi d'une valeur que
# personne n'a voulue.
GUARDRAIL_CPU_SHADOW_SAMPLE_RATE = env.float(
    "GUARDRAIL_CPU_SHADOW_SAMPLE_RATE", default=1.0
)
# Taux des bandes NON bloquantes en ombre (`clear`, `escalate`), lu par le
# service comme la precedente. Ajoute le 2026-09-19 : dix jours d'ombre en
# prod n'avaient produit que 9 `block` du meme prompt de benchmark, et le
# ratio `clear / total` ne vivait que dans des compteurs Prometheus en memoire
# de processus -- sans denominateur, l'ombre ne mesure aucun faux positif.
# 5 % par defaut : un echantillon, pas une ecriture par requete.
GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE = env.float(
    "GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE", default=0.05
)

# CHAINE DE CONFIANCE DE L'ARTEFACT (contrainte globale 11). `joblib.load`
# deserialise du pickle, donc EXECUTE DU CODE ARBITRAIRE. Le chemin ci-dessous
# est la SEULE source acceptee, et il ne derive JAMAIS d'une entree utilisateur :
#   train.py (ce depot) -> data/artifacts/*.joblib (gitignore, hors git)
#   -> sync_web_assets_to_gcs.sh -> gs://animetix-deploy-assets
#   -> cloudbuild.yaml `hydrate-web-assets` -> image web -> ce reglage.
# La chaine est interne de bout en bout. La consequence a ecrire noir sur blanc :
# L'ACCES EN ECRITURE A CE BUCKET VAUT L'EXECUTION DE CODE DANS LE CONTENEUR WEB
# DE PRODUCTION. Si un jour l'artefact venait d'ailleurs (Hub, depot tiers), ce
# raisonnement tombe : il faudrait un format sans execution (ONNX, ou les
# coefficients en JSON avec reconstruction locale du pipeline).
GUARDRAIL_CPU_ARTIFACT = env(
    "GUARDRAIL_CPU_ARTIFACT",
    default=str(PROJECT_ROOT / "data" / "artifacts" / "prompt_guard_char_ngram.joblib"),
)

# --- GEMINI ENTERPRISE AGENT PLATFORM ---
VERTEX_AI_AGENT_GATEWAY_ACTIVE = env.bool(
    "VERTEX_AI_AGENT_GATEWAY_ACTIVE", default=False
)
VERTEX_AI_AGENT_POLICY_ID = env("VERTEX_AI_AGENT_POLICY_ID", default="")
VERTEX_AI_AGENT_OBSERVABILITY_ACTIVE = env.bool(
    "VERTEX_AI_AGENT_OBSERVABILITY_ACTIVE", default=False
)
VERTEX_AI_AGENT_ID = env("VERTEX_AI_AGENT_ID", default="animetix-core-rag-agent")
