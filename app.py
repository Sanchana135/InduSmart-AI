"""INDUSMART AI — Flask Application Factory & Entry Point.

AI-Powered Industrial Energy and Process Optimization System.
Run locally on Windows PowerShell:
    python app.py
"""

import os

from flask import Flask, render_template

from config import Config
from database.db import db
from database.init_db import seed_database
from routes.analytics_routes import analytics_bp
from routes.api_routes import api_bp
from routes.auth_routes import auth_bp, get_current_user
from routes.energy_routes import energy_bp
from routes.main_routes import main_bp
from routes.ml_routes import ml_bp


def create_app(config_class=Config, seed_demo: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure required runtime directories exist
    os.makedirs(app.config["DATABASE_DIR"], exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["ML_MODELS_DIR"], exist_ok=True)

    # Initialize SQLAlchemy
    db.init_app(app)

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(energy_bp)
    app.register_blueprint(ml_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(api_bp)

    # Expose current user and app metadata globally in templates
    @app.context_processor
    def inject_globals():
        return {
            "current_user": get_current_user(),
            "app_name": "INDUSMART AI",
            "simulated_notice": "Simulated Industrial Data (Demo Mode)",
        }

    # Friendly error handlers
    @app.errorhandler(404)
    def not_found_error(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def file_too_large(_error):
        return render_template("errors/500.html", message="Uploaded file exceeds the 10 MB limit."), 413

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    # Initialize DB schema and seed demo data on startup
    with app.app_context():
        seed_database(force_demo_data=seed_demo)

    return app


app = create_app()


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="127.0.0.1", port=5000, debug=debug_mode)
