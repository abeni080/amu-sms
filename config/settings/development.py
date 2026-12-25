"""Development environment settings."""
from .base import *  # noqa: F401,F403

DEBUG = env.bool("DJANGO_DEBUG", default=True)  # noqa: F405

if not SECRET_KEY:  # noqa: F405
    # Development-only fallback; production enforces a real env secret.
    SECRET_KEY = "dev-only-insecure-key-set-DJANGO_SECRET_KEY-in-env"

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])  # noqa: F405

EMAIL_BACKEND = env(  # noqa: F405
    "EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)
