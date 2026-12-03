import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


class Settings:
    app_name: str = _get("APP_NAME", "API Transport Scolaire")
    database_path: str = _get("DATABASE_PATH", str(BASE_DIR / "data" / "transport.db"))
    jwt_secret: str = _get("JWT_SECRET", "changez-ce-secret-en-production")
    jwt_algorithme: str = "HS256"
    token_duree_minutes_admin: int = int(_get("TOKEN_DUREE_MINUTES_ADMIN", "480"))
    token_duree_minutes_parent: int = int(_get("TOKEN_DUREE_MINUTES_PARENT", "1440"))
    admin_nom: str = _get("ADMIN_NOM", "Administrateur")
    admin_email: str = _get("ADMIN_EMAIL", "admin@ecole.fr")
    admin_password: str = _get("ADMIN_PASSWORD", "admin123")
    host: str = _get("HOST", "127.0.0.1")
    port: int = int(_get("PORT", "8000"))

    smtp_host: str = _get("SMTP_HOST")
    smtp_port: int = int(_get("SMTP_PORT", "587"))
    smtp_tls: bool = _get("SMTP_TLS", "1") == "1"
    smtp_user: str = _get("SMTP_USER")
    smtp_password: str = _get("SMTP_PASSWORD")
    email_expediteur: str = _get("EMAIL_EXPEDITEUR", "transport@ecole.local")

    sms_provider: str = _get("SMS_PROVIDER", "log")
    sms_webhook_url: str = _get("SMS_WEBHOOK_URL")
    twilio_account_sid: str = _get("TWILIO_ACCOUNT_SID")
    twilio_auth_token: str = _get("TWILIO_AUTH_TOKEN")
    twilio_from: str = _get("TWILIO_FROM")

    log_notifications_path: str = _get("LOG_NOTIFICATIONS", str(BASE_DIR / "logs" / "notifications.log"))

    redis_url: str = _get("REDIS_URL", "")  # ex redis://redis:6379/0 (multi-process du temps reel)

    oauth_google_client_id: str = _get("OAUTH_GOOGLE_CLIENT_ID", "")
    oauth_google_client_secret: str = _get("OAUTH_GOOGLE_CLIENT_SECRET", "")
    oauth_google_redirect_uri: str = _get(
        "OAUTH_GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/api/auth/oauth/google/callback"
    )
    oauth_allowed_domains: str = _get("OAUTH_ALLOWED_DOMAINS", "")  # ex "ecole.fr,gmail.com"


settings = Settings()
