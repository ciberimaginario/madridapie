"""
Madrid Vertical — App factory.

Inicializa Flask con configuración, blueprints y context processors.
"""
import json
from pathlib import Path
from flask import Flask
from .config import Config


def create_app(config_class=Config):
    app = Flask(__name__,
                 static_folder="static",
                 template_folder="templates")
    app.config.from_object(config_class)

    # Cargar summary.json una vez al arrancar (datos de portada)
    with open(app.config["SUMMARY_PATH"], "r", encoding="utf-8") as f:
        app.summary = json.load(f)

    # Registrar blueprints
    from .routes.pages import pages_bp
    from .routes.api import api_bp
    from .routes.reports import reports_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(reports_bp)

    # Context processor: variables disponibles en TODOS los templates
    @app.context_processor
    def inject_globals():
        return {
            "site_name":     app.config["SITE_NAME"],
            "site_subtitle": app.config["SITE_SUBTITLE"],
            "group_name":    app.config["GROUP_NAME"],
            "summary":       app.summary,
            "flow_url":      app.config["FLOW_URL"],
            "logo_color":    app.config["LOGO_CIBERIMAGINARIO_COLOR"],
            "logo_white":    app.config["LOGO_CIBERIMAGINARIO_WHITE"],
        }

    # Error handlers
    @app.errorhandler(404)
    def not_found(e):
        from flask import render_template
        return render_template("404.html"), 404

    return app
