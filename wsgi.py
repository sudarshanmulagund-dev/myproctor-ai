# ============================================================
# ONLINE AI PROCTORING SYSTEM - WSGI Entry Point
# Use this file with gunicorn for production deployment
# ============================================================

import os
from app import app

if __name__ == "__main__":
    app.run()
