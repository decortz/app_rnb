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


def _database_url():
    url = os.environ.get("DATABASE_URL", "sqlite:///local.db")
    # Supabase / Railway a veces entregan "postgres://", SQLAlchemy exige "postgresql://"
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-cambiar-en-produccion")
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

    return app
