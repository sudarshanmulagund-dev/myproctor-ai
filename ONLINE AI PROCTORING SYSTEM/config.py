# ============================================================
# ONLINE AI PROCTORING SYSTEM - Configuration
# Defaults to MySQL. If MySQL is unreachable, the app
# automatically falls back to a local SQLite database so the
# project always runs on any machine.
# ============================================================

import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# ---- MySQL credentials (edit these for your MySQL setup) ----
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
    """Try MySQL first, fall back to SQLite if the server/auth fails."""
    try:
        import pymysql  # noqa: F401
        pymysql.connect(
            host=MYSQL_HOST,
            port=int(MYSQL_PORT),
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            connect_timeout=4,
        )
        return MYSQL_URI, "mysql"
    except Exception as exc:
        print("[DB] MySQL unavailable (%s). Falling back to SQLite." % exc)
        return SQLITE_URI, "sqlite"


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "oaps-dev-secret-change-me")

    # Face / upload folders
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads", "faces")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB

    MAX_WARNINGS = 5           # default fallback warnings
    FULL_ATTENTION = True
    
    # Separate violation limits
    MAX_GAZE_VIOLATIONS = 5    # Max attempts of seeing outside the screen
    MAX_MINIMIZE_LIMIT = 2     # Max attempts of minimizing the screen
    MAX_PHONE_DETECTIONS = 2   # Max phone detections before termination
    MAX_TAB_SWITCHES = 2       # Max tab switches before termination