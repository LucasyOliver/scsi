'''
Django settings for SCSI (Sistema de Gestão para Corretora de Seguros Inteligente).
Unified single settings file adhering to ADR-011 and Twelve-Factor App methodology.
'''

from pathlib import Path
import environ
from celery.schedules import crontab

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Initialize environment parser
env = environ.Env(
    DEBUG=(bool, False),
    TIME_ZONE=(str, 'America/Sao_Paulo'),
    LANGUAGE_CODE=(str, 'pt-br'),
)

# Read .env file from BASE_DIR if it exists
env_file = BASE_DIR / '.env'
if env_file.exists():
    environ.Env.read_env(env_file)

def get_secret(secret_name, default=None):
    """
    Reads a secret from Docker Secrets (/run/secrets/<name>) or falls back to environment.
    Adheres to PRD Section 29.2 and ADR-008.
    """
    secret_path = Path('/run/secrets') / secret_name
    if secret_path.exists():
        try:
            return secret_path.read_text(encoding='utf-8').strip()
        except Exception:
            pass
    return env(secret_name, default=default)


# Security Settings
SECRET_KEY = get_secret('DJANGO_SECRET_KEY', default=env('SECRET_KEY', default='django-insecure-default-change-me-immediately'))
DEBUG = env('DEBUG', default=False)
ALLOWED_HOSTS = env.list(
    'ALLOWED_HOSTS',
    default=['localhost', '127.0.0.1', 'testserver', 'scsi.digital', '.scsi.digital']
)
CSRF_TRUSTED_ORIGINS = env.list(
    'CSRF_TRUSTED_ORIGINS',
    default=['http://localhost:8000', 'https://scsi.digital', 'https://*.scsi.digital']
)

# Proxy and SSL Security (PRD Section 28, 42, 46.25)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True
USE_X_FORWARDED_PORT = True

SECURE_SSL_REDIRECT = env.bool('SECURE_SSL_REDIRECT', default=False)
SESSION_COOKIE_SECURE = env.bool('SESSION_COOKIE_SECURE', default=False)
CSRF_COOKIE_SECURE = env.bool('CSRF_COOKIE_SECURE', default=False)
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

# Application definition
INSTALLED_APPS = [
    # Core system configurations and overrides
    'core.apps.CoreConfig',

    # Core Django apps
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Foundation and architecture apps (Sprint 1)
    'base.apps.BaseConfig',

    # Tenant, accounts, and authentication (Sprint 2)
    'accounts.apps.AccountsConfig',
    'tenants.apps.TenantsConfig',

    # Core domain entities (Sprint 3, 4, 5, 6, 7)
    'clients.apps.ClientsConfig',
    'insurers.apps.InsurersConfig',
    'insurance.apps.InsuranceConfig',
    'claims.apps.ClaimsConfig',
    'crm.apps.CrmConfig',
    'commissions.apps.CommissionsConfig',
    'files.apps.FilesConfig',
    'notifications.apps.NotificationsConfig',
    'reports.apps.ReportsConfig',

    # Artificial Intelligence Subsystem (Sprint 12, PRD Section 21)
    'ai.apps.AiConfig',

    # Celery monitoring panel (Sprint 11, PRD Section 2.7)
    'dj_control_room_base',
    'dj_celery_panel',
]

AUTH_USER_MODEL = 'accounts.CustomUser'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Tenant resolution middleware (ADR-002, PRD Section 17.3)
    'tenants.middleware.TenantMiddleware',
]

ROOT_URLCONF = 'config.urls'

LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'tenants:dashboard'
LOGOUT_REDIRECT_URL = 'accounts:login'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                # Multi-tenant context processor
                'tenants.context_processors.tenant_context',
                # Internal notifications context processor
                'notifications.context_processors.notifications_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database Configuration (PostgreSQL mandatory via psycopg)
# Uses django-environ to parse DATABASE_URL
DATABASES = {
    'default': env.db(
        'DATABASE_URL',
        default='postgres://scsi_user:scsi_password@localhost:5432/scsi_db'
    )
}

# Cache & Result Backend (Redis mandatory - ADR-005, PRD Section 24.1)
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': env('REDIS_URL', default='redis://localhost:6379/0'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'KEY_PREFIX': 'scsi',
            'SOCKET_CONNECT_TIMEOUT': 5,
            'SOCKET_TIMEOUT': 5,
            'RETRY_ON_TIMEOUT': True,
        }
    }
}

# ==============================================================================
# Celery / RabbitMQ / Redis Asynchronous Task Pipeline (Sprint 11, PRD Section 24)
# ==============================================================================
# 1. Broker: RabbitMQ mandatory (ADR-005)
CELERY_BROKER_URL = env('CELERY_BROKER_URL', default='amqp://scsi_user:scsi_password@localhost:5672//')
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_TRANSPORT_OPTIONS = {
    'visibility_timeout': 3600,
    'max_retries': 5,
    'interval_start': 0,
    'interval_step': 0.2,
    'interval_max': 0.5,
}

# 2. Result Backend: Redis mandatory (ADR-005)
CELERY_RESULT_BACKEND = env('REDIS_URL', default='redis://localhost:6379/0')
CELERY_RESULT_EXTENDED = True
CELERY_RESULT_EXPIRES = 86400  # 24 hours result persistence in Redis
CELERY_TASK_TRACK_STARTED = True

# 3. Serialization and Timezone
CELERY_TIMEZONE = env('TIME_ZONE', default='America/Sao_Paulo')
CELERY_ENABLE_UTC = True
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'

# 4. Timeouts and Limits (PRD Section 24.3)
CELERY_TASK_TIME_LIMIT = 300       # Hard execution timeout (5 minutes - SIGKILL)
CELERY_TASK_SOFT_TIME_LIMIT = 240  # Soft timeout (4 minutes - raises SoftTimeLimitExceeded)

# 5. Routing and Queues
CELERY_TASK_DEFAULT_QUEUE = 'default'
CELERY_TASK_QUEUES = {
    'default': {'exchange': 'default', 'routing_key': 'default'},
    'reports': {'exchange': 'reports', 'routing_key': 'reports'},
    'notifications': {'exchange': 'notifications', 'routing_key': 'notifications'},
    'ai': {'exchange': 'ai', 'routing_key': 'ai'},
    'periodic': {'exchange': 'periodic', 'routing_key': 'periodic'},
}
CELERY_TASK_ROUTES = {
    'reports.tasks.*': {'queue': 'reports'},
    'notifications.tasks.*': {'queue': 'notifications'},
    'ai.tasks.*': {'queue': 'ai'},
    'insurance.tasks.*': {'queue': 'periodic'},
}

# 6. Periodic Beat Schedules (PRD Section 24.2)
CELERY_BEAT_SCHEDULE = {
    'daily-renewal-reminders': {
        'task': 'insurance.tasks.check_upcoming_renewals_task',
        'schedule': crontab(hour=7, minute=0),  # Daily at 07:00 AM
        'options': {'queue': 'periodic'},
    },
    'daily-cleanup-expired-reports': {
        'task': 'reports.tasks.cleanup_expired_reports_task',
        'schedule': crontab(hour=3, minute=0),  # Daily at 03:00 AM
        'options': {'queue': 'periodic'},
    },
}

# Artificial Intelligence Settings (OpenAI GPT-5.5-mini)
OPENAI_API_KEY = env('OPENAI_API_KEY', default='')
OPENAI_MODEL_NAME = env('OPENAI_MODEL_NAME', default='gpt-5.5-mini')

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization & Localization
LANGUAGE_CODE = env('LANGUAGE_CODE', default='pt-br')
TIME_ZONE = env('TIME_ZONE', default='America/Sao_Paulo')
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / env('STATIC_ROOT', default='staticfiles')
STATICFILES_DIRS = [BASE_DIR / 'static'] if (BASE_DIR / 'static').exists() else []

# Media files (Protected storage - see ADR-007 and ADR-014)
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / env('MEDIA_ROOT', default='media')
FILE_MAX_SIZE_BYTES = env.int('FILE_MAX_SIZE_BYTES', default=10 * 1024 * 1024)  # 10 MB default (Sprint 8)
FILE_ALLOWED_EXTENSIONS = env.list(
    'FILE_ALLOWED_EXTENSIONS',
    default=['pdf', 'jpg', 'jpeg', 'png', 'webp', 'docx', 'doc', 'xlsx', 'xls', 'csv', 'txt']
)

# Email Configuration
EMAIL_BACKEND = env('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend')
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='suporte@scsi.digital')

# Default Primary Key Field Type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# dj-celery-panel Configuration (PRD Section 26, Sprint 17)
# Restricts Celery admin monitoring strictly to technical superusers
DJ_CELERY_PANEL_SETTINGS = {
    'REQUIRE_SUPERUSER': True,
}

# Structured Production Logging (PRD Sections 41, 42, 44, 47 and Sprint 20)
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] [{levelname}] [{name}]: {message}',
            'style': '{',
        },
        'simple': {
            'format': '[{levelname}] {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': env('DJANGO_LOG_LEVEL', default='INFO'),
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': env('DJANGO_LOG_LEVEL', default='INFO'),
            'propagate': False,
        },
        'django.security': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
        'ai': {
            'handlers': ['console'],
            'level': env('DJANGO_LOG_LEVEL', default='INFO'),
            'propagate': False,
        },
        'core': {
            'handlers': ['console'],
            'level': env('DJANGO_LOG_LEVEL', default='INFO'),
            'propagate': False,
        },
    },
}


