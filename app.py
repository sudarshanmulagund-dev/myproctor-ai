# ============================================================
# ONLINE AI PROCTORING SYSTEM - Flask application entry point
# Run:  python app.py
# ============================================================
from datetime import datetime
import os

from flask import Flask, jsonify

from config import Config, build_database_uri
from extensions import db
from models import safe_upgrade_schema
from routes.admin import admin_bp
from routes.api import api_bp
from routes.auth import auth_bp
from routes.organization import organization_bp
from routes.student import student_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    uri, engine = build_database_uri()
    app.config["SQLALCHEMY_DATABASE_URI"] = uri
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["DB_ENGINE"] = engine

    # Configure Flask-Mail
    from flask_mail import Mail
    mail = Mail()
    mail.init_app(app)
    app.mail = mail

    # Prevent browser caching for security
    @app.after_request
    def add_security_headers(response):
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        return response

    db.init_app(app)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(organization_bp)
    app.register_blueprint(api_bp)

    with app.app_context():
        db.create_all()
        safe_upgrade_schema(app)
        from seed import seed_data
        seed_data(app)

    @app.route("/health")
    def health_check():
        return jsonify({
            "status": "healthy",
            "service": "Online AI Proctoring System",
            "db_engine": app.config.get("DB_ENGINE", "sqlite"),
            "timestamp": datetime.utcnow().isoformat()
        }), 200

    @app.context_processor
    def inject_globals():
        return {
            "db_engine": app.config.get("DB_ENGINE", "sqlite"),
            "now": datetime.utcnow,
            "datetime": datetime,
        }

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print("=" * 60)
    print("  AI PROCTORING SYSTEM")
    print("  DB Engine :", app.config.get("DB_ENGINE"))
    print("  Running   : http://127.0.0.1:%d" % port)
    print("  Admin     : http://127.0.0.1:%d/admin-login" % port)
    print("=" * 60)
    app.run(debug=True, host="127.0.0.1", port=port, use_reloader=True)