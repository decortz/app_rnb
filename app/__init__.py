import os

from dotenv import load_dotenv
from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

load_dotenv()

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


EN_RAILWAY = any(k.startswith("RAILWAY_") for k in os.environ)


def _database_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        if EN_RAILWAY:
            # Sin esto la app arrancaría guardando todo en un archivo temporal de Railway
            raise RuntimeError(
                "Falta la variable DATABASE_URL en Railway: copie la cadena de conexión de "
                "Supabase (Connect > Session pooler) en Variables del servicio.")
        return "sqlite:///local.db"
    # Supabase / Railway a veces entregan "postgres://", SQLAlchemy exige "postgresql://"
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):  # controlador psycopg 3
            url = "postgresql+psycopg://" + url[len(prefijo):]
    return url


def create_app():
    app = Flask(__name__)
    secret = os.environ.get("SECRET_KEY")
    if not secret and EN_RAILWAY:
        raise RuntimeError("Falta la variable SECRET_KEY en Railway.")
    app.config["SECRET_KEY"] = secret or "dev-solo-local"
    app.config["SQLALCHEMY_DATABASE_URI"] = _database_url()
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
    app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # fotos de hasta 15 MB

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Inicie sesión para continuar."

    from . import models  # noqa: F401
    from .auth import bp as auth_bp
    from .catalogos import bp as catalogos_bp
    from .fichas import bp as fichas_bp
    from .ordenes import bp as ordenes_bp
    from .seed import init_db

    app.register_blueprint(auth_bp)
    app.register_blueprint(catalogos_bp)
    app.register_blueprint(ordenes_bp)
    app.register_blueprint(fichas_bp)

    from .permisos import puede
    from .models import ROLES, TIPOS_SERVICIO

    app.jinja_env.globals.update(puede=puede, ROLES=ROLES, TIPOS_SERVICIO=TIPOS_SERVICIO)

    with app.app_context():
        init_db()
        motor = db.engine.url
        app.logger.warning("Base de datos: %s en %s", motor.get_backend_name(), motor.host or motor.database)

    @app.route("/salud")
    def salud():
        return {"estado": "ok", "base_de_datos": db.engine.url.get_backend_name()}

    return app
