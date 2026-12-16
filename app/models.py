from datetime import datetime
from zoneinfo import ZoneInfo

from flask_login import UserMixin
from sqlalchemy import DateTime, true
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

TIPOS_SERVICIO = ["Reencauche", "PAT"]  # PAT = Pedido de Asistencia Técnica o garantía

# Estados de cada llanta (lo que ve el cliente como avance) y el documento que los marca
ESTADOS_LLANTA = {
    "Recolectada": "D2 Orden de producción",
    "Ingresó a planta": "Operador logístico registra la fecha",
    "Ingresó a producción": "Operador logístico entrega a industria",
    "Finalizada": "D3 Ficha de trabajo",
    "Rechazada": "D3 Ficha de trabajo",
    "En proceso de facturación": "D4 Factura",
    "En proceso de entrega": "D5 / D6",
}


ZONA = ZoneInfo("America/Bogota")


class AhoraColombia(FunctionElement):
    """Valor por defecto en la base de datos: hora de Colombia también en los registros que
    se inserten directo en Supabase (que trabaja en UTC)."""
    type = DateTime()
    inherit_cache = True


@compiles(AhoraColombia, "postgresql")
def _ahora_pg(_elemento, _compilador, **_kw):
    return "(now() AT TIME ZONE 'America/Bogota')"


@compiles(AhoraColombia)
def _ahora_otro(_elemento, _compilador, **_kw):
    return "CURRENT_TIMESTAMP"


AHORA_SQL = AhoraColombia()


def ahora():
    """Fecha y hora de Colombia, sin importar la zona horaria del servidor."""
    return datetime.now(ZONA).replace(tzinfo=None)


def hoy():
    return ahora().date()


class Activo:
    activo = db.Column(db.Boolean, default=True, server_default=true(), nullable=False)


# ---------------------------------------------------------------- usuarios

class Usuario(UserMixin, db.Model):
    __tablename__ = "usuarios"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    rol = db.Column(db.String(40), nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"))
    activo = db.Column(db.Boolean, default=True, server_default=true(), nullable=False)

    cliente = db.relationship("Cliente")

    def set_password(self, pwd):
        self.password_hash = generate_password_hash(pwd)

    def check_password(self, pwd):
        try:
            return check_password_hash(self.password_hash or "", pwd)
        except ValueError:  # contraseña guardada sin cifrar (p. ej. insertada a mano en Supabase)
            return False

    @property
    def is_active(self):
        return self.activo

    @property
    def rol_nombre(self):
        return ROLES.get(self.rol, self.rol)


@login_manager.user_loader
def cargar_usuario(user_id):
    return db.session.get(Usuario, int(user_id))


# ---------------------------------------------------------------- catálogos

class Planta(Activo, db.Model):
    __tablename__ = "plantas"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    ciudad = db.Column(db.String(120), nullable=False)

    def __str__(self):
        return f"{self.nombre} - {self.ciudad}"


class Distribuidor(Activo, db.Model):
    __tablename__ = "distribuidores"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(160), nullable=False)

    def __str__(self):
        return self.nombre


class Cliente(Activo, db.Model):
    __tablename__ = "clientes"
    id = db.Column(db.Integer, primary_key=True)
    nit = db.Column(db.String(30), unique=True, nullable=False)
    razon_social = db.Column(db.String(200), nullable=False)
    direccion = db.Column(db.String(200))
    correo_contacto = db.Column(db.String(160))
    telefono_contacto = db.Column(db.String(40))

    sedes = db.relationship("Sede", back_populates="cliente", order_by="Sede.nombre")

    def __str__(self):
        return f"{self.razon_social} ({self.nit})"


class Sede(Activo, db.Model):
    __tablename__ = "sedes"
    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    nombre = db.Column(db.String(160), nullable=False)
    direccion = db.Column(db.String(200))
    ciudad = db.Column(db.String(120))

    cliente = db.relationship("Cliente", back_populates="sedes")

    def __str__(self):
        return self.nombre


class MarcaLlanta(Activo, db.Model):
    __tablename__ = "marcas_llanta"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), unique=True, nullable=False)

    def __str__(self):
        return self.nombre


class Medida(Activo, db.Model):
    """Ancho / alto, ej. 295/80"""
    __tablename__ = "medidas"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(40), unique=True, nullable=False)

    def __str__(self):
        return self.nombre


class Rin(Activo, db.Model):
    __tablename__ = "rines"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(20), unique=True, nullable=False)

    def __str__(self):
        return self.nombre


class Banda(Activo, db.Model):
    __tablename__ = "bandas"
    id = db.Column(db.Integer, primary_key=True)
    marca = db.Column(db.String(120), nullable=False)
    diseno = db.Column(db.String(120), nullable=False)
    referencia = db.Column(db.String(120))
    codigo = db.Column(db.String(60), unique=True, nullable=False)
    ancho = db.Column(db.Numeric(8, 2))

    def __str__(self):
        return f"{self.marca} {self.diseno} ({self.codigo})"


class DisenoOriginal(Activo, db.Model):
    __tablename__ = "disenos_originales"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), unique=True, nullable=False)

    def __str__(self):
        return self.nombre


class CodigoFVU(Activo, db.Model):
    """Códigos FVU de rechazo en planta (lista que se carga en Supabase)."""
    __tablename__ = "codigos_fvu"
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), unique=True, nullable=False)
    descripcion = db.Column(db.String(250), nullable=False)

    def __str__(self):
        return f"{self.codigo} - {self.descripcion}"


class MotivoRechazoObvio(Activo, db.Model):
    """Códigos de rechazo obvio en el patio del cliente (lista que se carga en Supabase)."""
    __tablename__ = "motivos_rechazo_obvio"
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), unique=True, nullable=False)
    descripcion = db.Column(db.String(250), nullable=False)

    def __str__(self):
        return f"{self.codigo} - {self.descripcion}"


class PuestoTrabajo(Activo, db.Model):
    """Puestos / etapas de la planta (para indicar dónde se rechazó una llanta)."""
    __tablename__ = "puestos_trabajo"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), unique=True, nullable=False)

    def __str__(self):
        return self.nombre


class Proveedor(Activo, db.Model):
    __tablename__ = "proveedores"
    id = db.Column(db.Integer, primary_key=True)
    nit = db.Column(db.String(30))
    nombre = db.Column(db.String(200), nullable=False)

    def __str__(self):
        return self.nombre


class MateriaPrima(Activo, db.Model):
    __tablename__ = "materias_primas"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), unique=True, nullable=False)
    unidad = db.Column(db.String(10), default="kg", server_default="kg", nullable=False)

    def __str__(self):
        return self.nombre


class Parche(Activo, db.Model):
    __tablename__ = "parches"
    id = db.Column(db.Integer, primary_key=True)
    referencia = db.Column(db.String(20), unique=True, nullable=False)

    def __str__(self):
        return self.referencia


# ---------------------------------------------------------------- D1 Orden de reencauche

class OrdenReencauche(db.Model):
    __tablename__ = "ordenes_reencauche"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo
    fecha = db.Column(db.DateTime, default=ahora, server_default=AHORA_SQL, nullable=False)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    sede_id = db.Column(db.Integer, db.ForeignKey("sedes.id"))
    observaciones = db.Column(db.Text)

    creado_por = db.relationship("Usuario")
    cliente = db.relationship("Cliente")
    sede = db.relationship("Sede")
    items = db.relationship("OrdenReencaucheItem", cascade="all, delete-orphan",
                            back_populates="orden")
    ordenes_produccion = db.relationship("OrdenProduccion", back_populates="orden_reencauche")

    @property
    def cantidad_total(self):
        return sum(i.cantidad for i in self.items)

    @property
    def consecutivo(self):
        return f"OR-{self.id:05d}"


class OrdenReencaucheItem(db.Model):
    __tablename__ = "ordenes_reencauche_items"
    id = db.Column(db.Integer, primary_key=True)
    orden_id = db.Column(db.Integer, db.ForeignKey("ordenes_reencauche.id"), nullable=False)
    rin_id = db.Column(db.Integer, db.ForeignKey("rines.id"), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)

    orden = db.relationship("OrdenReencauche", back_populates="items")
    rin = db.relationship("Rin")


# ---------------------------------------------------------------- D2 Orden de producción

class OrdenProduccion(db.Model):
    __tablename__ = "ordenes_produccion"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo
    fecha = db.Column(db.DateTime, default=ahora, server_default=AHORA_SQL, nullable=False)
    orden_reencauche_id = db.Column(db.Integer, db.ForeignKey("ordenes_reencauche.id"),
                                    nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    sede_id = db.Column(db.Integer, db.ForeignKey("sedes.id"), nullable=False)
    planta_id = db.Column(db.Integer, db.ForeignKey("plantas.id"), nullable=False)
    distribuidor_id = db.Column(db.Integer, db.ForeignKey("distribuidores.id"))
    operador_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    observaciones = db.Column(db.Text)
    firma_nombre = db.Column(db.String(160))
    firma_url = db.Column(db.String(500))
    foto_url = db.Column(db.String(500))

    orden_reencauche = db.relationship("OrdenReencauche", back_populates="ordenes_produccion")
    cliente = db.relationship("Cliente")
    sede = db.relationship("Sede")
    planta = db.relationship("Planta")
    distribuidor = db.relationship("Distribuidor")
    operador = db.relationship("Usuario")
    llantas = db.relationship("LlantaOP", cascade="all, delete-orphan",
                              back_populates="orden", order_by="LlantaOP.id")
    rechazos = db.relationship("RechazoObvio", cascade="all, delete-orphan",
                               back_populates="orden", order_by="RechazoObvio.id")

    @property
    def consecutivo(self):
        return f"OP-{self.id:05d}"

    def cantidad_por_servicio(self):
        conteo = {t: 0 for t in TIPOS_SERVICIO}
        for ll in self.llantas:
            conteo[ll.tipo_servicio] = conteo.get(ll.tipo_servicio, 0) + 1
        return conteo


class LlantaOP(db.Model):
    """Cada llanta recibida en la orden de producción. Será la base de la ficha de trabajo."""
    __tablename__ = "llantas_op"
    id = db.Column(db.Integer, primary_key=True)
    orden_id = db.Column(db.Integer, db.ForeignKey("ordenes_produccion.id"), nullable=False)
    tipo_servicio = db.Column(db.String(20), nullable=False)
    serie = db.Column(db.String(60), nullable=False)  # número de fuego del cliente
    marca_id = db.Column(db.Integer, db.ForeignKey("marcas_llanta.id"), nullable=False)
    medida_id = db.Column(db.Integer, db.ForeignKey("medidas.id"), nullable=False)
    rin_id = db.Column(db.Integer, db.ForeignKey("rines.id"), nullable=False)
    banda_id = db.Column(db.Integer, db.ForeignKey("bandas.id"), nullable=False)
    estado = db.Column(db.String(40), default="Recolectada", server_default="Recolectada",
                       nullable=False)
    fecha_ingreso_planta = db.Column(db.Date)
    ingreso_planta_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    fecha_ingreso_produccion = db.Column(db.DateTime)
    ingreso_produccion_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))

    orden = db.relationship("OrdenProduccion", back_populates="llantas")
    ingreso_planta_por = db.relationship("Usuario", foreign_keys=[ingreso_planta_por_id])
    ingreso_produccion_por = db.relationship("Usuario", foreign_keys=[ingreso_produccion_por_id])
    ficha = db.relationship("FichaTrabajo", back_populates="llanta", uselist=False)
    marca = db.relationship("MarcaLlanta")
    medida = db.relationship("Medida")
    rin = db.relationship("Rin")
    banda = db.relationship("Banda")


class RechazoObvio(db.Model):
    __tablename__ = "rechazos_obvios"
    id = db.Column(db.Integer, primary_key=True)
    orden_id = db.Column(db.Integer, db.ForeignKey("ordenes_produccion.id"), nullable=False)
    serie = db.Column(db.String(60))
    codigo = db.Column(db.String(30), nullable=False)  # manual por ahora; luego lista de Supabase
    observacion = db.Column(db.String(250))

    orden = db.relationship("OrdenProduccion", back_populates="rechazos")


# ---------------------------------------------------------------- D3 Ficha de trabajo

class FichaTrabajo(db.Model):
    """Una por llanta. La llena el supervisor de planta al terminar la producción."""
    __tablename__ = "fichas_trabajo"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo
    llanta_id = db.Column(db.Integer, db.ForeignKey("llantas_op.id"), unique=True, nullable=False)
    supervisor_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    codigo_producto = db.Column(db.String(60), nullable=False)  # producto terminado solicitado
    diseno_original_id = db.Column(db.Integer, db.ForeignKey("disenos_originales.id"),
                                   nullable=False)
    dot = db.Column(db.String(30), nullable=False)
    serial = db.Column(db.String(60), nullable=False)  # consecutivo interno de industria
    banda_id = db.Column(db.Integer, db.ForeignKey("bandas.id"))  # banda realmente aplicada
    ancho_banda = db.Column(db.Numeric(8, 2))  # copiado de la banda al guardar
    peso_banda = db.Column(db.Numeric(8, 3))  # kg
    lote_banda = db.Column(db.String(60))
    resultado = db.Column(db.String(20), nullable=False)  # Finalizada / Rechazada
    codigo_fvu = db.Column(db.String(30))  # manual por ahora
    puesto_rechazo_id = db.Column(db.Integer, db.ForeignKey("puestos_trabajo.id"))
    observaciones = db.Column(db.Text)
    fecha_finalizacion = db.Column(db.DateTime, default=ahora, server_default=AHORA_SQL,
                                   nullable=False)

    llanta = db.relationship("LlantaOP", back_populates="ficha")
    supervisor = db.relationship("Usuario")
    diseno_original = db.relationship("DisenoOriginal")
    banda = db.relationship("Banda")
    puesto_rechazo = db.relationship("PuestoTrabajo")
    consumos = db.relationship("ConsumoMateria", cascade="all, delete-orphan",
                               back_populates="ficha")
    parches = db.relationship("ConsumoParche", cascade="all, delete-orphan",
                              back_populates="ficha")

    @property
    def consecutivo(self):
        return f"FT-{self.id:05d}"

    def vidas_previas(self):
        """Cuántas fichas anteriores tiene el mismo serial (reencauches previos)."""
        return FichaTrabajo.query.filter(FichaTrabajo.serial == self.serial,
                                         FichaTrabajo.id != self.id,
                                         FichaTrabajo.resultado == "Finalizada").count()


class ConsumoMateria(db.Model):
    __tablename__ = "consumos_materia"
    id = db.Column(db.Integer, primary_key=True)
    ficha_id = db.Column(db.Integer, db.ForeignKey("fichas_trabajo.id"), nullable=False)
    materia_id = db.Column(db.Integer, db.ForeignKey("materias_primas.id"), nullable=False)
    kg = db.Column(db.Numeric(8, 3), nullable=False)

    ficha = db.relationship("FichaTrabajo", back_populates="consumos")
    materia = db.relationship("MateriaPrima")


class ConsumoParche(db.Model):
    __tablename__ = "consumos_parche"
    id = db.Column(db.Integer, primary_key=True)
    ficha_id = db.Column(db.Integer, db.ForeignKey("fichas_trabajo.id"), nullable=False)
    parche_id = db.Column(db.Integer, db.ForeignKey("parches.id"), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)

    ficha = db.relationship("FichaTrabajo", back_populates="parches")
    parche = db.relationship("Parche")


# ---------------------------------------------------------------- D4 Factura (registro)

class Factura(db.Model):
    """La factura se genera en el software contable; aquí se registra para el control."""
    __tablename__ = "facturas"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo de la app
    numero_factura = db.Column(db.String(40), unique=True, nullable=False)  # del software contable
    fecha_factura = db.Column(db.Date, nullable=False)
    orden_produccion_id = db.Column(db.Integer, db.ForeignKey("ordenes_produccion.id"),
                                    nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    fecha_registro = db.Column(db.DateTime, default=ahora, server_default=AHORA_SQL,
                               nullable=False)
    observaciones = db.Column(db.Text)

    orden = db.relationship("OrdenProduccion")
    cliente = db.relationship("Cliente")
    creado_por = db.relationship("Usuario")
    llantas = db.relationship("FacturaLlanta", cascade="all, delete-orphan",
                              back_populates="factura")

    @property
    def consecutivo(self):
        return f"FA-{self.id:05d}"


class FacturaLlanta(db.Model):
    __tablename__ = "facturas_llantas"
    id = db.Column(db.Integer, primary_key=True)
    factura_id = db.Column(db.Integer, db.ForeignKey("facturas.id"), nullable=False)
    llanta_id = db.Column(db.Integer, db.ForeignKey("llantas_op.id"), unique=True, nullable=False)
    precio = db.Column(db.Numeric(14, 2))  # precio del servicio, tomado del software contable

    factura = db.relationship("Factura", back_populates="llantas")
    llanta = db.relationship("LlantaOP")


# ---------------------------------------------------------------- D5 Documento de rechazo

class DocumentoRechazo(db.Model):
    __tablename__ = "documentos_rechazo"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo
    orden_produccion_id = db.Column(db.Integer, db.ForeignKey("ordenes_produccion.id"),
                                    nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    fecha = db.Column(db.DateTime, default=ahora, server_default=AHORA_SQL, nullable=False)
    observaciones = db.Column(db.Text)

    orden = db.relationship("OrdenProduccion")
    cliente = db.relationship("Cliente")
    creado_por = db.relationship("Usuario")
    llantas = db.relationship("DocumentoRechazoLlanta", cascade="all, delete-orphan",
                              back_populates="documento")

    @property
    def consecutivo(self):
        return f"DR-{self.id:05d}"


class DocumentoRechazoLlanta(db.Model):
    """Llantas rechazadas en planta; el código FVU sale de su ficha de trabajo."""
    __tablename__ = "documentos_rechazo_llantas"
    id = db.Column(db.Integer, primary_key=True)
    documento_id = db.Column(db.Integer, db.ForeignKey("documentos_rechazo.id"), nullable=False)
    llanta_id = db.Column(db.Integer, db.ForeignKey("llantas_op.id"), unique=True, nullable=False)

    documento = db.relationship("DocumentoRechazo", back_populates="llantas")
    llanta = db.relationship("LlantaOP")


# ---------------------------------------------------------------- D6 Remisión

class Remision(db.Model):
    __tablename__ = "remisiones"
    id = db.Column(db.Integer, primary_key=True)  # consecutivo
    orden_produccion_id = db.Column(db.Integer, db.ForeignKey("ordenes_produccion.id"),
                                    nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    fecha = db.Column(db.DateTime, default=ahora, server_default=AHORA_SQL, nullable=False)
    firma_nombre = db.Column(db.String(160))
    firma_url = db.Column(db.String(500))
    foto_url = db.Column(db.String(500))
    observaciones = db.Column(db.Text)

    orden = db.relationship("OrdenProduccion")
    cliente = db.relationship("Cliente")
    creado_por = db.relationship("Usuario")
    llantas = db.relationship("RemisionLlanta", cascade="all, delete-orphan",
                              back_populates="remision")

    @property
    def consecutivo(self):
        return f"RM-{self.id:05d}"


class RemisionLlanta(db.Model):
    """Cada llanta entregada; su factura o documento de rechazo se toman de la llanta."""
    __tablename__ = "remisiones_llantas"
    id = db.Column(db.Integer, primary_key=True)
    remision_id = db.Column(db.Integer, db.ForeignKey("remisiones.id"), nullable=False)
    llanta_id = db.Column(db.Integer, db.ForeignKey("llantas_op.id"), unique=True, nullable=False)

    remision = db.relationship("Remision", back_populates="llantas")
    llanta = db.relationship("LlantaOP")
