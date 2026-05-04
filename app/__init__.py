import os
import click
from flask import Flask
from flask.cli import AppGroup
from flask_cors import CORS
from .extensions import db, migrate
from .routes import events_bp, reservations_bp
from .scheduler import start_scheduler


def create_app(config_override: dict = None) -> Flask:
    app = Flask(__name__)

    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/catalog"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret")
    app.config["RESERVATION_TTL_MINUTES"] = int(os.getenv("RESERVATION_TTL_MINUTES", 10))
    app.config["INTERNAL_API_KEY"] = os.getenv("INTERNAL_API_KEY", "dev-internal-key")

    if config_override:
        app.config.update(config_override)

    db.init_app(app)
    migrate.init_app(app, db)

    # Habilita CORS apenas nos endpoints públicos de leitura de eventos.
    # Endpoints internos (/reserve, /confirm, /cancel) exigem X-Internal-Key
    # e nunca são chamados pelo browser, mas ficam cobertos pela mesma política.
    cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    CORS(app, resources={
        r"/events/*": {"origins": cors_origins.split(",")},
    })

    app.register_blueprint(events_bp)
    app.register_blueprint(reservations_bp)

    # --- CLI commands ---
    seed_commands = AppGroup("seed")

    @seed_commands.command("all")
    def seed_all():
        """Popula o banco com dados iniciais."""
        from .seeds import seed_events
        seed_events()

    @seed_commands.command("undo")
    def seed_undo():
        """Remove os dados de seed do banco."""
        from .seeds import undo_events
        undo_events()

    app.cli.add_command(seed_commands)
    # --------------------

    if not app.config.get("TESTING"):
        start_scheduler(app)

    return app
