"""Tablas de la app.

Catálogos (datos estáticos): catalogo_llantas, catalogo_reencauche, catalogo_fvu,
catalogo_materiales y clientes (con sus sedes dentro).
Documentos: d1_orden_reencauche ... d6_remision.
Los datos que un documento hereda de otro se copian tal cual, para que cada tabla se pueda
leer sola en Supabase.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from flask_login import UserMixin
from sqlalchemy import JSON, DateTime, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, login_manager

ROLES = {
    "admin": "Administrador",
    "rtc": "RTC (Responsable Técnico / Comercial)",
    "cliente": "Cliente",
    "operador_logistico": "Operador logístico",
    "coordinador_logistico": "Coordinador logístico",
    "supervisor_planta": "Supervisor de planta",
    "auxiliar_administrativo": "Auxiliar administrativo",
    "compras_inventarios": "Costos e inventarios",
}
# Trabajan en una sola planta: deben tenerla asignada y solo ven los documentos de esa planta
ROLES_PLANTA = {"operador_logistico", "supervisor_planta", "auxiliar_administrativo"}

# Servicios de la D2: clave (para el formulario) -> nombre (lo que se guarda en la tabla)
SERVICIOS = {
    "reencauche": "Reencauche",
    "maquila": "Maquila",
    "pat": "PAT",  # Pedido de Asistencia Técnica o garantía
    "reparacion": "Reparación",
    "compra_carcasa": "Compra de carcasa",
    "disposicion_final": "Disposición final",
}
TIPOS_SERVICIO = list(SERVICIOS.values())
# Solo estos llevan banda solicitada y pasan por ficha de trabajo (D3)
SERVICIOS_CON_BANDA = ["Reencauche", "Maquila"]

PLANTAS = ["Zona Franca (Cota)", "Tubará (Barranquilla)", "Duitama (Duitama)", "Cali (Cali)",
           "Sabaneta (Medellín)"]

# Estado de cada llanta (lo que ve el cliente) y quién lo marca
ESTADOS = [
    "Recolectada",                # D2
    "Ingresó a planta",           # operador logístico registra la fecha
    "Ingresó a producción",       # operador logístico entrega a industria
    "Finalizada", "Rechazada",    # D3
    "En proceso de facturación",  # D4 (llantas finalizadas)
    "En proceso de entrega",      # D5 (rechazadas) o D6 creada
    "Entregada",                  # D6 firmada por el cliente
]
RECHAZO_OBVIO = "Rechazo obvio"   # llanta no recibida en el patio (queda en la D2)

ZONA = ZoneInfo("America/Bogota")

# Listas dentro de una fila: JSONB en PostgreSQL, JSON en SQLite (pruebas)
Lista = JSON().with_variant(JSONB(), "postgresql")


def ahora():
    """Fecha y hora de Colombia, sin importar la zona horaria del servidor."""
    return datetime.now(ZONA).replace(tzinfo=None)


def hoy():
    return ahora().date()


class AhoraColombia(FunctionElement):
    """Valor por defecto en la base: hora de Colombia también en filas insertadas en Supabase."""
    type = DateTime()
    inherit_cache = True


@compiles(AhoraColombia, "postgresql")
def _ahora_pg(_e, _c, **_kw):
    return "(now() AT TIME ZONE 'America/Bogota')"


@compiles(AhoraColombia)
def _ahora_otro(_e, _c, **_kw):
    return "CURRENT_TIMESTAMP"


def Fecha(**kw):  # noqa: N802
    return db.Column(db.DateTime, default=ahora, server_default=AhoraColombia(), **kw)


def Usuario_fk(**kw):  # noqa: N802
    return db.Column(db.Integer, db.ForeignKey("usuarios.id"), **kw)


# ---------------------------------------------------------------- usuarios

class Usuario(UserMixin, db.Model):
    __tablename__ = "usuarios"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    rol = db.Column(db.String(40), nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id", ondelete="SET NULL"))  # solo rol Cliente
    planta = db.Column(db.String(60))  # solo los roles de ROLES_PLANTA
    activo = db.Column(db.Boolean, default=True, server_default=true(), nullable=False)
    # Recuperar contraseña: el usuario la pide desde el ingreso y el administrador la asigna
    solicitud_clave = db.Column(db.DateTime)  # cuándo la pidió (vacío = sin solicitud)
    cambiar_clave = db.Column(db.Boolean, default=False)  # debe cambiarla al entrar

    cliente = db.relationship("Cliente")

    def set_password(self, pwd):
        self.password_hash = generate_password_hash(pwd)

    def check_password(self, pwd):
        try:
            return check_password_hash(self.password_hash or "", pwd)
        except ValueError:  # contraseña guardada sin cifrar (p. ej. insertada a mano)
            return False

    @property
    def is_active(self):
        return bool(self.activo)

    @property
    def rol_nombre(self):
        return ROLES.get(self.rol, self.rol)


@login_manager.user_loader
def cargar_usuario(user_id):
    return db.session.get(Usuario, int(user_id))


# ---------------------------------------------------------------- catálogos

class Cliente(db.Model):
    __tablename__ = "clientes"
    id = db.Column(db.Integer, primary_key=True)
    nit = db.Column(db.String(30), unique=True, nullable=False)
    nombre = db.Column(db.String(200), nullable=False)
    direccion = db.Column(db.String(200))
    ciudad = db.Column(db.String(120))
    correo_contacto = db.Column(db.String(160))
    telefono_contacto = db.Column(db.String(40))
    cantidad_sedes = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    sedes = db.Column(Lista, default=list)  # [{"nombre", "direccion", "ciudad"}]
    activo = db.Column(db.Boolean, default=True, server_default=true(), nullable=False)

    def __str__(self):
        return f"{self.nombre} ({self.nit})"

    @property
    def nombres_sedes(self):
        return [s.get("nombre", "") for s in (self.sedes or []) if s.get("nombre")]


class CatalogoLlantas(db.Model):
    """Carcasas: marca, diseño (labrado original), dimensión (medida, ej. 295/80) y rin."""
    __tablename__ = "catalogo_llantas"
    id = db.Column(db.Integer, primary_key=True)
    marca = db.Column(db.String(120), nullable=False)
    diseno = db.Column(db.String(120))
    dimension = db.Column(db.String(60))
    rin = db.Column(db.String(20))


# Estado de cada fila del catálogo de reencauche. La app solo ofrece las confirmadas.
ESTADOS_REENCAUCHE = ["confirmada", "por_confirmar", "sin_banda", "sin_producto", "retirada"]


class CatalogoReencauche(db.Model):
    """Base única de bandas y productos: una fila por cada banda (materia prima) que se le puede
    poner a un producto terminado, con la receta de esa llanta."""
    __tablename__ = "catalogo_reencauche"
    __table_args__ = (db.UniqueConstraint("codigo_producto", "codigo_banda",
                                          name="catalogo_reencauche_combinacion"),)
    id = db.Column(db.Integer, primary_key=True)
    estado = db.Column(db.String(20), nullable=False)
    # Producto terminado: con este nombre y código sale la llanta
    codigo_producto = db.Column(db.String(60), nullable=False, default="", server_default="")
    producto_diseno = db.Column(db.String(120))
    marca = db.Column(db.String(120))
    dimension = db.Column(db.String(120))  # 295/80R22.5
    rin = db.Column(db.String(120))
    tamano = db.Column(db.String(120))  # receta: grande / pequeña
    # Banda del proveedor (materia prima)
    codigo_banda = db.Column(db.String(60), nullable=False, default="", server_default="")
    banda_diseno = db.Column(db.String(200))
    ancho_banda = db.Column(db.Numeric(12, 3))  # mm
    peso_banda_kg = db.Column(db.Numeric(12, 3))
    valor_kg = db.Column(db.Numeric(14, 3))
    # Receta: consumo por llanta
    cojin_riven_kg = db.Column(db.Numeric(12, 3))
    cordon_ralen_kg = db.Column(db.Numeric(12, 3))
    orbic_rimen_kg = db.Column(db.Numeric(12, 3))
    cemento_renit_kg = db.Column(db.Numeric(12, 3))
    observacion = db.Column(db.Text)


class CatalogoFVU(db.Model):
    """Códigos de rechazo (FVU y rechazo obvio, según la categoría)."""
    __tablename__ = "catalogo_fvu"
    codigo = db.Column(db.String(30), primary_key=True)
    descripcion = db.Column(db.String(250), nullable=False)
    categoria = db.Column(db.String(120))

    def __str__(self):
        return f"{self.codigo} - {self.descripcion}"


class CatalogoMateriales(db.Model):
    """Materias primas, parches y proveedores en una sola tabla (se mejorará después)."""
    __tablename__ = "catalogo_materiales"
    id = db.Column(db.Integer, primary_key=True)
    materia_prima = db.Column(db.String(120), nullable=False)  # Caucho, Goma, Parche...
    referencia = db.Column(db.String(120))  # para parches: 8, 20, 22...
    proveedor = db.Column(db.String(200))
    marca = db.Column(db.String(120))
    costo = db.Column(db.Numeric(14, 2))
    lote = db.Column(db.String(60))


# ---------------------------------------------------------------- D1 Orden de reencauche

class D1OrdenReencauche(db.Model):
    __tablename__ = "d1_orden_reencauche"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo
    fecha = Fecha(nullable=False)
    rtc_id = Usuario_fk(nullable=False)  # quien la crea (RTC o cliente)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    sede = db.Column(db.String(160))
    planta = db.Column(db.String(60))  # vacía solo en órdenes anteriores a este campo
    cantidad_llantas = db.Column(db.Integer, nullable=False)
    llantas_por_rin = db.Column(Lista, nullable=False)  # [{"rin", "cantidad"}]
    observaciones = db.Column(db.Text)

    rtc = db.relationship("Usuario")
    cliente = db.relationship("Cliente")

    @property
    def consecutivo(self):
        return f"OR-{self.id:05d}"


# ---------------------------------------------------------------- D2 Orden de producción

class D2OrdenProduccion(db.Model):
    """Una fila por llanta. Las llantas de una misma orden comparten numero_op."""
    __tablename__ = "d2_orden_produccion"
    id = db.Column(db.Integer, primary_key=True)
    numero_op = db.Column(db.Integer, nullable=False, index=True)
    fecha = Fecha(nullable=False)
    d1_id = db.Column(db.Integer, db.ForeignKey("d1_orden_reencauche.id"), nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    sede = db.Column(db.String(160), nullable=False)
    planta = db.Column(db.String(60), nullable=False)  # viene de la D1
    distribuidor = db.Column(db.String(160))
    operador_id = Usuario_fk(nullable=False)
    # Datos de la llanta
    tipo_servicio = db.Column(db.String(20))
    serie = db.Column(db.String(60))  # número de fuego del cliente
    marca = db.Column(db.String(120))
    medida = db.Column(db.String(60))
    rin = db.Column(db.String(20))
    diseno_original = db.Column(db.String(120))  # de catalogo_llantas, según marca y medida
    # Lo que pide el cliente (solo Reencauche y Maquila): marca y diseño del producto terminado
    banda_solicitada = db.Column(db.String(200))  # "RECAMIC XMZ2"
    marca_solicitada = db.Column(db.String(120))
    diseno_solicitado = db.Column(db.String(120))
    # Rechazo obvio en el patio (la llanta no se recibe)
    codigo_rechazo = db.Column(db.String(30))
    observacion_llanta = db.Column(db.String(250))
    # Avance
    estado = db.Column(db.String(40), default="Recolectada", server_default="Recolectada",
                       nullable=False)
    fecha_ingreso_planta = db.Column(db.Date)
    fecha_ingreso_produccion = db.Column(db.DateTime)
    # Datos de la orden (iguales en todas sus filas)
    observaciones = db.Column(db.Text)
    firma_nombre = db.Column(db.String(160))
    firma_url = db.Column(db.String(500))
    foto_url = db.Column(db.String(500))

    d1 = db.relationship("D1OrdenReencauche")
    cliente = db.relationship("Cliente")
    operador = db.relationship("Usuario")
    d3 = db.relationship("D3FichaTrabajo", back_populates="d2", uselist=False)

    @property
    def consecutivo(self):
        return f"OP-{self.numero_op:05d}"

    @property
    def es_rechazo_obvio(self):
        return self.estado == RECHAZO_OBVIO


# ---------------------------------------------------------------- D3 Ficha de trabajo

class D3FichaTrabajo(db.Model):
    """Una por llanta de reencauche; la llena el supervisor de planta al terminar."""
    __tablename__ = "d3_ficha_trabajo"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo
    d2_id = db.Column(db.Integer, db.ForeignKey("d2_orden_produccion.id"), unique=True,
                      nullable=False)
    # Heredados de la D2
    numero_op = db.Column(db.Integer, nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    serie = db.Column(db.String(60))
    marca = db.Column(db.String(120))
    medida = db.Column(db.String(60))
    rin = db.Column(db.String(20))
    banda_solicitada = db.Column(db.String(200))
    diseno_original = db.Column(db.String(120))  # viene de la D2
    fecha_inicio = db.Column(db.DateTime)  # cuando ingresó a producción
    # Llenados por industria
    dot = db.Column(db.String(30), nullable=False)
    serial = db.Column(db.String(60), nullable=False)  # consecutivo interno de industria
    # Copiados de catalogo_reencauche según la combinación elegida (nadie los digita). Vacíos si
    # la llanta se rechazó antes de ponerle banda.
    codigo_producto = db.Column(db.String(60))
    producto_diseno = db.Column(db.String(120))
    producto_marca = db.Column(db.String(120))
    banda_codigo = db.Column(db.String(120))
    banda_diseno = db.Column(db.String(200))
    ancho_banda = db.Column(db.String(60))
    peso_banda = db.Column(db.Numeric(8, 3))  # kg
    cojin_riven_kg = db.Column(db.Numeric(8, 3))
    cordon_ralen_kg = db.Column(db.Numeric(8, 3))
    orbic_rimen_kg = db.Column(db.Numeric(8, 3))
    cemento_renit_kg = db.Column(db.Numeric(8, 3))
    lote_banda = db.Column(db.String(60))  # lo escribe el supervisor
    parches = db.Column(Lista, default=list)  # [{"referencia", "cantidad"}]
    resultado = db.Column(db.String(20), nullable=False)  # Finalizada / Rechazada
    codigo_fvu = db.Column(db.String(30))
    observaciones = db.Column(db.Text)
    supervisor_id = Usuario_fk(nullable=False)
    fecha_finalizacion = Fecha(nullable=False)

    d2 = db.relationship("D2OrdenProduccion", back_populates="d3")
    cliente = db.relationship("Cliente")
    supervisor = db.relationship("Usuario")

    @property
    def consecutivo(self):
        return f"FT-{self.id:05d}"

    def vidas_previas(self):
        """Reencauches anteriores finalizados con el mismo serial."""
        return D3FichaTrabajo.query.filter(D3FichaTrabajo.serial == self.serial,
                                           D3FichaTrabajo.id != self.id,
                                           D3FichaTrabajo.resultado == "Finalizada").count()


# ---------------------------------------------------------------- D4, D5, D6

class D4Factura(db.Model):
    """Registro de la factura del software contable."""
    __tablename__ = "d4_factura"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo de la app
    numero_factura = db.Column(db.String(40), unique=True, nullable=False)
    fecha_factura = db.Column(db.Date, nullable=False)
    numero_op = db.Column(db.Integer, nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    llantas = db.Column(Lista, nullable=False)
    # [{"d2_id","d3_id","serie","medida","rin","banda","codigo_producto","precio"}]
    valor_total = db.Column(db.Numeric(14, 2))
    observaciones = db.Column(db.Text)
    creado_por_id = Usuario_fk(nullable=False)
    fecha_registro = Fecha(nullable=False)

    cliente = db.relationship("Cliente")
    creado_por = db.relationship("Usuario")

    @property
    def consecutivo(self):
        return f"FA-{self.id:05d}"


class D5DocumentoRechazo(db.Model):
    __tablename__ = "d5_documento_rechazo"
    id = db.Column(db.Integer, primary_key=True)
    numero_op = db.Column(db.Integer, nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    llantas = db.Column(Lista, nullable=False)
    # [{"d2_id","d3_id","serie","medida","rin","codigo_fvu"}]
    observaciones = db.Column(db.Text)
    creado_por_id = Usuario_fk(nullable=False)
    fecha = Fecha(nullable=False)

    cliente = db.relationship("Cliente")
    creado_por = db.relationship("Usuario")

    @property
    def consecutivo(self):
        return f"DR-{self.id:05d}"


class D6Remision(db.Model):
    __tablename__ = "d6_remision"
    id = db.Column(db.Integer, primary_key=True)
    numero_op = db.Column(db.Integer, nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    sede = db.Column(db.String(160))
    facturas = db.Column(db.String(300))  # números de factura incluidos
    documentos_rechazo = db.Column(db.String(300))
    llantas = db.Column(Lista, nullable=False)
    # [{"d2_id","d3_id","serie","medida","rin","resultado","factura","documento_rechazo"}]
    observaciones = db.Column(db.Text)
    creado_por_id = Usuario_fk(nullable=False)  # coordinador logístico
    fecha = Fecha(nullable=False)
    entregado_por_id = Usuario_fk()  # operador que entrega (usuario en la app al firmar)
    fecha_entrega = db.Column(db.DateTime)
    firma_nombre = db.Column(db.String(160))
    firma_url = db.Column(db.String(500))
    foto_url = db.Column(db.String(500))

    cliente = db.relationship("Cliente")
    creado_por = db.relationship("Usuario", foreign_keys=[creado_por_id])
    entregado_por = db.relationship("Usuario", foreign_keys=[entregado_por_id])

    @property
    def consecutivo(self):
        return f"RM-{self.id:05d}"
