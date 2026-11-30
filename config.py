# ============================================================
# ONLINE AI PROCTORING SYSTEM - Configuration
# Supports PostgreSQL (DATABASE_URL), MySQL, and SQLite fallback.
# ============================================================

import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

DATABASE_URL = os.environ.get("DATABASE_URL")

# ---- MySQL credentials (optional) ----
MYSQL_USER = os.environ.get("OAPS_MYSQL_USER", "root")
MYSQL_PASSWORD = os.environ.get("OAPS_MYSQL_PASSWORD", "")
MYSQL_HOST = os.environ.get("OAPS_MYSQL_HOST", "localhost")
MYSQL_PORT = os.environ.get("OAPS_MYSQL_PORT", "3306")
MYSQL_DATABASE = os.environ.get("OAPS_MYSQL_DATABASE", "ai_proctoring_system")

MYSQL_URI = (
    "mysql+pymysql://{u}:{p}@{h}:{pt}/{db}?charset=utf8mb4"
).format(u=MYSQL_USER, p=MYSQL_PASSWORD, h=MYSQL_HOST, pt=MYSQL_PORT, db=MYSQL_DATABASE)

SQLITE_URI = "sqlite:///" + os.path.join(BASE_DIR, "proctoring.db")


def build_database_uri():
    """Resolve database URI: checks DATABASE_URL (e.g. Render/PostgreSQL), then MySQL, then SQLite."""
    # 1. Production PostgreSQL / Cloud DB via DATABASE_URL
    if DATABASE_URL:
        uri = DATABASE_URL
        if uri.startswith("postgres://"):
            uri = uri.replace("postgres://", "postgresql://", 1)
        engine_type = "postgresql" if "postgres" in uri else "database"
        return uri, engine_type

    # 2. Try MySQL if explicitly configured or localhost
    if os.environ.get("OAPS_MYSQL_HOST") or os.environ.get("OAPS_MYSQL_PASSWORD"):
        try:
            import pymysql  # noqa: F401
            pymysql.connect(
                host=MYSQL_HOST,
                port=int(MYSQL_PORT),
                user=MYSQL_USER,
                password=MYSQL_PASSWORD,
                connect_timeout=2,
            )
            return MYSQL_URI, "mysql"
        except Exception as exc:
            print("[DB] MySQL unavailable (%s). Falling back to SQLite." % exc)
            return SQLITE_URI, "sqlite"

    # 3. Default safe local fallback
    return SQLITE_URI, "sqlite"


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "oaps-dev-secret-change-me")

    # Face / upload folders
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads", "faces")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB

    # ── Proctoring limits ──────────────────────────────────────────────
    # Total violations before auto-cancellation (catch-all)
    MAX_WARNINGS = 8

    # Gaze: how long (seconds) student must continuously look away to fire
    GAZE_AWAY_SECONDS = 4.0           # used by FaceEngine time-window

    # Type-specific violation limits (independent counters)
    MAX_GAZE_VIOLATIONS  = 10          # warning-only, never cancels
    MAX_MINIMIZE_LIMIT   = 2           # tab switch / fullscreen / minimize
    MAX_PHONE_DETECTIONS = 3           # phone detected N times → cancel
    MAX_TAB_SWITCHES     = 3           # alias for MAX_MINIMIZE_LIMIT

    # ── Email (OTP) ────────────────────────────────────────────────────
    MAIL_SERVER         = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT           = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS        = os.environ.get("MAIL_USE_TLS", "True").lower() == "true"
    MAIL_USERNAME       = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD       = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "")
    FULL_ATTENTION      = True