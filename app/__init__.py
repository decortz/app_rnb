import os

from dotenv import load_dotenv
from flask import Flask, render_template, request
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy.engine import make_url

load_dotenv()

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


LOGO_WEB = "https://renoboy.com/wp-content/uploads/2020/05/renoboy-logo.png.webp"


def en_railway():
    return any(k.startswith("RAILWAY_") for k in os.environ)

# Pistas para los errores de conexión más comunes con Supabase
PISTAS = [
    (("network is unreachable", "cannot assign requested address", "no route to host"),
     "Railway no alcanza la conexión directa de Supabase (solo funciona por IPv6). Use en "
     "DATABASE_URL la cadena del 'Session pooler' (Supabase > Connect > Session pooler)."),
    (("password authentication failed",),
     "La contraseña de la base de datos no es correcta. Revise DATABASE_URL o cambie la "
     "contraseña en Supabase > Project Settings > Database."),
    (("tenant or user not found",),
     "En el Session pooler el usuario debe ser 'postgres.SU_PROYECTO', tal como lo muestra "
     "Supabase > Connect."),
    (("could not translate host name", "name or service not known", "nodename nor servname"),
     "El servidor (host) de DATABASE_URL está mal escrito o tiene caracteres de más."),
    (("timeout", "timed out"),
     "La base de datos no respondió a tiempo. Revise host y puerto en DATABASE_URL."),
    (("invalid literal for int", "port"),
     "DATABASE_URL está mal formada: probablemente la contraseña tiene símbolos o quedaron "
     "los corchetes [ ]."),
]


def _pista(mensaje):
    m = mensaje.lower()
    for claves, pista in PISTAS:
        if any(c in m for c in claves):
            return pista
    return "Revise DATABASE_URL en las variables de Railway."


def _ocultar(texto, url):
    """Quita la contraseña de cualquier mensaje antes de mostrarlo o registrarlo."""
    try:
        clave = url.password
    except Exception:  # noqa: BLE001
        clave = None
    return texto.replace(clave, "****") if clave else texto


def _database_url(problemas):
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        if en_railway():
            problemas.append("Falta la variable DATABASE_URL en Railway.")
            return None
        return "sqlite:///local.db"
    # Supabase / Railway a veces entregan "postgres://"; se usa el controlador psycopg 3
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            url = "postgresql+psycopg://" + url[len(prefijo):]
    try:
        u = make_url(url)
        _ = u.port  # falla si la contraseña rompió la estructura de la URI
    except Exception as e:  # noqa: BLE001
        problemas.append(f"DATABASE_URL está mal formada ({type(e).__name__}). " + _pista("port"))
        return None
    acceso = url.split("://", 1)[1].split("/")[0] if "/" in url.split("://", 1)[1] else ""
    credenciales = url.split("://", 1)[1].rsplit("@", 1)[0] if "@" in url else ""
    clave = credenciales.split(":", 1)[1] if ":" in credenciales else ""
    if any(ch in clave for ch in "@#/?") or acceso.count("@") > 1:
        problemas.append("DATABASE_URL está mal formada: la contraseña tiene símbolos (@ # / ?). "
                         "Cámbiela en Supabase por una solo con letras y números.")
        return None
    if "[" in url or "]" in url:
        problemas.append("DATABASE_URL todavía tiene corchetes [ ]: quítelos junto con "
                         "'YOUR-PASSWORD' y deje solo la contraseña.")
        return None
    return url


def create_app():
    app = Flask(__name__)
    # Problemas de configuración: la app arranca igual y los muestra en /salud, para no
    # quedar "Crashed" sin explicación.
    problemas = []
    secret = os.environ.get("SECRET_KEY")
    if not secret and en_railway():
        problemas.append("Falta la variable SECRET_KEY en Railway.")
    app.config["SECRET_KEY"] = secret or os.urandom(32).hex()
    url = _database_url(problemas)
    app.config["SQLALCHEMY_DATABASE_URI"] = url or "sqlite://"
    opciones = {"pool_pre_ping": True}
    if url and url.startswith("postgresql"):
        opciones["connect_args"] = {"connect_timeout": 10}
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = opciones
    app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # fotos de hasta 15 MB

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Inicie sesión para continuar."

    from . import models  # noqa: F401
    from .auth import bp as auth_bp
    from .catalogos import bp as catalogos_bp
    from .cierre import bp as cierre_bp
    from .datos import bp as datos_bp
    from .estado import bp as estado_bp
    from .fichas import bp as fichas_bp
    from .ordenes import bp as ordenes_bp
    from .seed import init_db

    app.register_blueprint(auth_bp)
    app.register_blueprint(catalogos_bp)
    app.register_blueprint(ordenes_bp)
    app.register_blueprint(fichas_bp)
    app.register_blueprint(cierre_bp)
    app.register_blueprint(datos_bp)
    app.register_blueprint(estado_bp)

    from .auth import solicitudes_pendientes
    from .datos import puede_entrar as puede_datos
    from .models import ROLES, TIPOS_SERVICIO
    from .permisos import puede

    # Logo: el archivo app/static/logo.webp si está en el repositorio; si no, el del sitio web
    logo_local = os.path.join(app.static_folder, "logo.webp")
    logo_url = "/static/logo.webp" if os.path.exists(logo_local) else LOGO_WEB
    app.jinja_env.globals.update(puede=puede, ROLES=ROLES, TIPOS_SERVICIO=TIPOS_SERVICIO,
                                 LOGO_URL=logo_url, SOLICITUDES_CLAVE=solicitudes_pendientes,
                                 PUEDE_DATOS=puede_datos)

    if url and not problemas:
        with app.app_context():
            motor = db.engine.url
            try:
                app.config["PROPIETARIO"] = init_db()
                from .seed import revisar_esquema
                app.config["ESQUEMA"] = revisar_esquema()
                for d in app.config["ESQUEMA"]:
                    app.logger.error("ESQUEMA: %s", d)
                app.logger.warning("Base de datos: %s en %s", motor.get_backend_name(),
                                   motor.host or motor.database)
            except Exception as e:  # noqa: BLE001
                db.session.rollback()
                texto = _ocultar(f"{type(e).__name__}: {e}", motor).splitlines()[0][:300]
                problemas.append(f"No se pudo conectar a la base de datos (usuario '{motor.username}', "
                                 f"servidor '{motor.host}', puerto {motor.port}): {texto}. "
                                 f"{_pista(texto)}")
    for p in problemas:
        app.logger.error("CONFIGURACIÓN: %s", p)
    app.config["PROBLEMAS"] = problemas

    from .storage import revisar_storage

    @app.route("/salud")
    def salud():
        if problemas:
            return {"estado": "error", "problemas": problemas}, 503
        return {"estado": "ok", "base_de_datos": db.engine.url.get_backend_name(),
                "propietario": app.config.get("PROPIETARIO"),
                "esquema": _esquema_actual() or "coincide con la app",
                "firmas_y_fotos": revisar_storage()}

    def _esquema_actual():
        """Revisa la base en cada consulta (no la copia del arranque)."""
        from .seed import revisar_esquema
        try:
            return revisar_esquema()
        except Exception as e:  # noqa: BLE001
            db.session.rollback()
            return [f"No se pudo revisar: {type(e).__name__}"]

    @app.before_request
    def bloquear_si_hay_problemas():
        if problemas and request.endpoint not in ("salud", "static"):
            return render_template("error.html", mensaje="La app no está configurada: " +
                                   " ".join(problemas)), 503

    return app
