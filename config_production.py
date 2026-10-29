# ============================================================
# ONLINE AI PROCTORING SYSTEM - Production Configuration
# ============================================================

import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# ---- Production Database Configuration ----
# Use environment variables for sensitive data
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
    """Use MySQL in production, SQLite only as fallback."""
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
    # Security - CHANGE THIS IN PRODUCTION
    SECRET_KEY = os.environ.get("SECRET_KEY", "CHANGE-THIS-TO-A-RANDOM-SECRET-KEY")
    
    # Production settings
    DEBUG = False
    TESTING = False
    
    # Face / upload folders
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads", "faces")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB

    MAX_WARNINGS = 8
    FULL_ATTENTION = True
    
    # Violation limits
    MAX_GAZE_VIOLATIONS = 10
    MAX_MINIMIZE_LIMIT = 3
    MAX_PHONE_DETECTIONS = 3
    MAX_TAB_SWITCHES = 3
    
    # Email configuration for OTP
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "True").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "")
    
    # Twilio SMS configuration
    TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
    TWILIO_PHONE_NUMBER = os.environ.get("TWILIO_PHONE_NUMBER", "")
