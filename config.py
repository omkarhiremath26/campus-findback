"""Application configuration loaded securely from environment variables."""

import os
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load variables from .env if present (local development)
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Central configuration for Flask, sessions, uploads, and MariaDB/MySQL."""

    FLASK_ENV = os.environ.get("FLASK_ENV", "development")
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-fallback-key-change-in-env")

    # MariaDB / MySQL connection settings
    DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.environ.get("DB_PORT", 3306))
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
    DB_NAME = os.environ.get("DB_NAME", "campus_lost_found")
    DB_SSL = os.environ.get("DB_SSL", "false").lower() in ("1", "true", "yes")
    DB_SSL_VERIFY = os.environ.get("DB_SSL_VERIFY", "true").lower() in ("1", "true", "yes")

    # File upload settings
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB limit
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Session cookie hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = FLASK_ENV == "production"
