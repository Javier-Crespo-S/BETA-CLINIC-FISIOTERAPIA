import os


class Config:
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://localhost/beta_clinic_dev",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"hide_parameters": True}
    MAX_CONTENT_LENGTH = 16 * 1024
    CORS_ALLOWED_ORIGINS = os.environ.get("CORS_ALLOWED_ORIGINS", "")
    RATELIMIT_STORAGE_URI = os.environ.get(
        "RATELIMIT_STORAGE_URI",
        "memory://",
    )
    API_DEFAULT_LIMIT = os.environ.get("API_DEFAULT_LIMIT", "120 per minute")
    API_HUECOS_LIMIT = os.environ.get("API_HUECOS_LIMIT", "60 per minute")
    API_CODIGO_GESTION_LIMIT = os.environ.get(
        "API_CODIGO_GESTION_LIMIT",
        "10 per minute",
    )
    API_VERIFICACIONES_SOLICITAR_LIMIT = os.environ.get(
        "API_VERIFICACIONES_SOLICITAR_LIMIT",
        "5 per minute",
    )
    API_VERIFICACIONES_CONFIRMAR_LIMIT = os.environ.get(
        "API_VERIFICACIONES_CONFIRMAR_LIMIT",
        "10 per minute",
    )
    API_CITAS_PUBLICA_LIMIT = os.environ.get(
        "API_CITAS_PUBLICA_LIMIT",
        "10 per minute",
    )
    TRUSTED_PROXY_COUNT = os.environ.get("TRUSTED_PROXY_COUNT", "0")
    EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "desactivado").lower()
    EMAIL_VERIFICATION_HMAC_KEY = os.environ.get(
        "EMAIL_VERIFICATION_HMAC_KEY",
        "",
    )
    FRONTEND_URL = os.environ.get("FRONTEND_URL", "")
    DEBUG = os.environ.get("FLASK_DEBUG", "").lower() in {"1", "true", "yes"}
