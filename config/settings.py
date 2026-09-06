'''
Django settings for SCSI (Sistema de Gestão para Corretora de Seguros Inteligente).
Unified single settings file adhering to ADR-011 and Twelve-Factor App methodology.
'''

from pathlib import Path
import environ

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

# Security Settings
SECRET_KEY = env('SECRET_KEY', default='django-insecure-default-change-me-immediately')
DEBUG = env('DEBUG', default=False)
ALLOWED_HOSTS = env.list(
    'ALLOWED_HOSTS',
    default=['localhost', '127.0.0.1', 'testserver', 'scsi.digital', '.scsi.digital']
)
CSRF_TRUSTED_ORIGINS = env.list(
    'CSRF_TRUSTED_ORIGINS',
    default=['http://localhost:8000', 'https://scsi.digital', 'https://*.scsi.digital']
)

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

# Cache & Result Backend (Redis mandatory)
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': env('REDIS_URL', default='redis://localhost:6379/0'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'KEY_PREFIX': 'scsi',
        }
    }
}

# Celery Task Queue Settings
CELERY_BROKER_URL = env('CELERY_BROKER_URL', default='amqp://scsi_user:scsi_password@localhost:5672//')
CELERY_RESULT_BACKEND = env('REDIS_URL', default='redis://localhost:6379/0')
CELERY_TIMEZONE = env('TIME_ZONE', default='America/Sao_Paulo')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TASK_TRACK_STARTED = True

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
