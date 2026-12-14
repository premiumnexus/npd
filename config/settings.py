import os
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv('DEBUG', '1') == '1'
SECRET_KEY = os.getenv('SECRET_KEY', 'local-development-only-cu-food')
if not DEBUG and SECRET_KEY == 'local-development-only-cu-food':
    raise RuntimeError('Set SECRET_KEY for production')
ALLOWED_HOSTS = [host.strip() for host in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',') if host.strip()]
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.getenv('CSRF_TRUSTED_ORIGINS', '').split(',') if origin.strip()]
INSTALLED_APPS = ['django.contrib.admin','django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.messages','django.contrib.staticfiles','rest_framework','development']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR/'templates'],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
if os.getenv('CUFOOD_SQLITE') == '1':
    DATABASES = {'default': {'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'db.sqlite3','OPTIONS':{'timeout':30}}}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('DB_NAME', 'cu_food'),
            'USER': os.getenv('DB_USER', 'cu_food'),
            'PASSWORD': os.getenv('DB_PASSWORD', ''),
            'HOST': os.getenv('DB_HOST', '127.0.0.1'),
            'PORT': os.getenv('DB_PORT', '5432'),
            'OPTIONS': {
                'connect_timeout': 10,
                'sslmode': os.getenv('DB_SSLMODE', 'prefer'),
            },
        },
    }
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR/'static']
STATIC_ROOT = BASE_DIR/'.store'/'static'
MEDIA_ROOT = BASE_DIR/'.store'/'media'
MEDIA_URL = '/media/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
TIME_ZONE = 'Asia/Ulaanbaatar'
LANGUAGE_CODE = 'mn'
USE_I18N = True
USE_TZ = True
LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/login/'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = True
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES':['rest_framework.authentication.SessionAuthentication'],'DEFAULT_PERMISSION_CLASSES':['rest_framework.permissions.IsAuthenticated']}
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
WSGI_APPLICATION = 'config.wsgi.application'

# Delivery is performed by process_email_notifications, outside web requests.
# Native installs may keep SMTP values in the ignored local_settings.py file.
# Environment variables take precedence; local settings do not override the DB.
if (BASE_DIR / 'config' / 'local_settings.py').exists():
    from . import local_settings as _local_smtp
else:
    _local_smtp = None


def _mail_setting(name, default):
    value = getattr(_local_smtp, name, default)
    if isinstance(value, bool):
        value = '1' if value else '0'
    return os.getenv(name, str(value))


EMAIL_NOTIFICATIONS_ENABLED = _mail_setting('EMAIL_NOTIFICATIONS_ENABLED', '0') == '1'
APPLICATION_BASE_URL = _mail_setting('APPLICATION_BASE_URL', 'https://lime.cumongol.mn').rstrip('/')
EMAIL_BACKEND = _mail_setting('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = _mail_setting('EMAIL_HOST', '')
EMAIL_PORT = int(_mail_setting('EMAIL_PORT', '587'))
EMAIL_HOST_USER = _mail_setting('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = _mail_setting('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = _mail_setting('EMAIL_USE_TLS', '1') == '1'
EMAIL_USE_SSL = _mail_setting('EMAIL_USE_SSL', '0') == '1'
EMAIL_TIMEOUT = int(_mail_setting('EMAIL_TIMEOUT', '10'))
DEFAULT_FROM_EMAIL = _mail_setting('DEFAULT_FROM_EMAIL', '')
