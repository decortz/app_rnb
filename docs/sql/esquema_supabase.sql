-- =====================================================================
-- APP RNB - Esquema de base de datos para Supabase (PostgreSQL)
-- Generado desde app/models.py con scripts/generar_sql.py. No editar a mano.
--
-- Cómo usarlo: Supabase > SQL Editor > New query > pegar todo > Run.
-- Se puede ejecutar varias veces: no borra ni duplica nada.
--
-- Contenido:
--   1. Catálogos (bases de datos cerradas)
--   2. Usuarios
--   3. Documentos D1 a D6 y sus llantas
--   4. Seguridad: RLS activado en todas las tablas (la API pública de
--      Supabase no puede leer ni escribir; solo la app y el dueño del proyecto)
--   5. Datos iniciales: parches y materias primas
--
-- El primer usuario administrador lo crea la app al arrancar, con las
-- variables ADMIN_EMAIL y ADMIN_PASSWORD de Railway (la contraseña se
-- guarda cifrada, por eso no va en este archivo).
-- =====================================================================

BEGIN;

-- Tabla: bandas
CREATE TABLE IF NOT EXISTS bandas (
	id SERIAL NOT NULL, 
	marca VARCHAR(120) NOT NULL, 
	diseno VARCHAR(120) NOT NULL, 
	referencia VARCHAR(120), 
	codigo VARCHAR(60) NOT NULL, 
	ancho NUMERIC(8, 2), 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (codigo)
);

-- Tabla: clientes
CREATE TABLE IF NOT EXISTS clientes (
	id SERIAL NOT NULL, 
	nit VARCHAR(30) NOT NULL, 
	razon_social VARCHAR(200) NOT NULL, 
	direccion VARCHAR(200), 
	correo_contacto VARCHAR(160), 
	telefono_contacto VARCHAR(40), 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nit)
);

-- Tabla: codigos_fvu
CREATE TABLE IF NOT EXISTS codigos_fvu (
	id SERIAL NOT NULL, 
	codigo VARCHAR(30) NOT NULL, 
	descripcion VARCHAR(250) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (codigo)
);

-- Tabla: disenos_originales
CREATE TABLE IF NOT EXISTS disenos_originales (
	id SERIAL NOT NULL, 
	nombre VARCHAR(120) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nombre)
);

-- Tabla: distribuidores
CREATE TABLE IF NOT EXISTS distribuidores (
	id SERIAL NOT NULL, 
	nombre VARCHAR(160) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id)
);

-- Tabla: marcas_llanta
CREATE TABLE IF NOT EXISTS marcas_llanta (
	id SERIAL NOT NULL, 
	nombre VARCHAR(120) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nombre)
);

-- Tabla: materias_primas
CREATE TABLE IF NOT EXISTS materias_primas (
	id SERIAL NOT NULL, 
	nombre VARCHAR(120) NOT NULL, 
	unidad VARCHAR(10) DEFAULT 'kg' NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nombre)
);

-- Tabla: medidas
CREATE TABLE IF NOT EXISTS medidas (
	id SERIAL NOT NULL, 
	nombre VARCHAR(40) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nombre)
);

-- Tabla: motivos_rechazo_obvio
CREATE TABLE IF NOT EXISTS motivos_rechazo_obvio (
	id SERIAL NOT NULL, 
	codigo VARCHAR(30) NOT NULL, 
	descripcion VARCHAR(250) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (codigo)
);

-- Tabla: parches
CREATE TABLE IF NOT EXISTS parches (
	id SERIAL NOT NULL, 
	referencia VARCHAR(20) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (referencia)
);

-- Tabla: plantas
CREATE TABLE IF NOT EXISTS plantas (
	id SERIAL NOT NULL, 
	nombre VARCHAR(120) NOT NULL, 
	ciudad VARCHAR(120) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id)
);

-- Tabla: proveedores
CREATE TABLE IF NOT EXISTS proveedores (
	id SERIAL NOT NULL, 
	nit VARCHAR(30), 
	nombre VARCHAR(200) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id)
);

-- Tabla: puestos_trabajo
CREATE TABLE IF NOT EXISTS puestos_trabajo (
	id SERIAL NOT NULL, 
	nombre VARCHAR(120) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nombre)
);

-- Tabla: rines
CREATE TABLE IF NOT EXISTS rines (
	id SERIAL NOT NULL, 
	nombre VARCHAR(20) NOT NULL, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nombre)
);

-- Tabla: sedes
CREATE TABLE IF NOT EXISTS sedes (
	id SERIAL NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	nombre VARCHAR(160) NOT NULL, 
	direccion VARCHAR(200), 
	ciudad VARCHAR(120), 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id)
);

-- Tabla: usuarios
CREATE TABLE IF NOT EXISTS usuarios (
	id SERIAL NOT NULL, 
	nombre VARCHAR(120) NOT NULL, 
	email VARCHAR(160) NOT NULL, 
	password_hash VARCHAR(256) NOT NULL, 
	rol VARCHAR(40) NOT NULL, 
	cliente_id INTEGER, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id)
);

-- Tabla: ordenes_reencauche
CREATE TABLE IF NOT EXISTS ordenes_reencauche (
	id SERIAL NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	creado_por_id INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	sede_id INTEGER, 
	observaciones TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(creado_por_id) REFERENCES usuarios (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(sede_id) REFERENCES sedes (id)
);

-- Tabla: ordenes_produccion
CREATE TABLE IF NOT EXISTS ordenes_produccion (
	id SERIAL NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	orden_reencauche_id INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	sede_id INTEGER NOT NULL, 
	planta_id INTEGER NOT NULL, 
	distribuidor_id INTEGER, 
	operador_id INTEGER NOT NULL, 
	observaciones TEXT, 
	firma_nombre VARCHAR(160), 
	firma_url VARCHAR(500), 
	foto_url VARCHAR(500), 
	PRIMARY KEY (id), 
	FOREIGN KEY(orden_reencauche_id) REFERENCES ordenes_reencauche (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(sede_id) REFERENCES sedes (id), 
	FOREIGN KEY(planta_id) REFERENCES plantas (id), 
	FOREIGN KEY(distribuidor_id) REFERENCES distribuidores (id), 
	FOREIGN KEY(operador_id) REFERENCES usuarios (id)
);

-- Tabla: ordenes_reencauche_items
CREATE TABLE IF NOT EXISTS ordenes_reencauche_items (
	id SERIAL NOT NULL, 
	orden_id INTEGER NOT NULL, 
	rin_id INTEGER NOT NULL, 
	cantidad INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(orden_id) REFERENCES ordenes_reencauche (id), 
	FOREIGN KEY(rin_id) REFERENCES rines (id)
);

-- Tabla: documentos_rechazo
CREATE TABLE IF NOT EXISTS documentos_rechazo (
	id SERIAL NOT NULL, 
	orden_produccion_id INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	creado_por_id INTEGER NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	observaciones TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(orden_produccion_id) REFERENCES ordenes_produccion (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(creado_por_id) REFERENCES usuarios (id)
);

-- Tabla: facturas
CREATE TABLE IF NOT EXISTS facturas (
	id SERIAL NOT NULL, 
	numero_factura VARCHAR(40) NOT NULL, 
	fecha_factura DATE NOT NULL, 
	orden_produccion_id INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	creado_por_id INTEGER NOT NULL, 
	fecha_registro TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	observaciones TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (numero_factura), 
	FOREIGN KEY(orden_produccion_id) REFERENCES ordenes_produccion (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(creado_por_id) REFERENCES usuarios (id)
);

-- Tabla: llantas_op
CREATE TABLE IF NOT EXISTS llantas_op (
	id SERIAL NOT NULL, 
	orden_id INTEGER NOT NULL, 
	tipo_servicio VARCHAR(20) NOT NULL, 
	serie VARCHAR(60) NOT NULL, 
	marca_id INTEGER NOT NULL, 
	medida_id INTEGER NOT NULL, 
	rin_id INTEGER NOT NULL, 
	banda_id INTEGER NOT NULL, 
	estado VARCHAR(40) DEFAULT 'Recolectada' NOT NULL, 
	fecha_ingreso_planta DATE, 
	ingreso_planta_por_id INTEGER, 
	fecha_ingreso_produccion TIMESTAMP WITHOUT TIME ZONE, 
	ingreso_produccion_por_id INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(orden_id) REFERENCES ordenes_produccion (id), 
	FOREIGN KEY(marca_id) REFERENCES marcas_llanta (id), 
	FOREIGN KEY(medida_id) REFERENCES medidas (id), 
	FOREIGN KEY(rin_id) REFERENCES rines (id), 
	FOREIGN KEY(banda_id) REFERENCES bandas (id), 
	FOREIGN KEY(ingreso_planta_por_id) REFERENCES usuarios (id), 
	FOREIGN KEY(ingreso_produccion_por_id) REFERENCES usuarios (id)
);

-- Tabla: rechazos_obvios
CREATE TABLE IF NOT EXISTS rechazos_obvios (
	id SERIAL NOT NULL, 
	orden_id INTEGER NOT NULL, 
	serie VARCHAR(60), 
	codigo VARCHAR(30) NOT NULL, 
	observacion VARCHAR(250), 
	PRIMARY KEY (id), 
	FOREIGN KEY(orden_id) REFERENCES ordenes_produccion (id)
);

-- Tabla: remisiones
CREATE TABLE IF NOT EXISTS remisiones (
	id SERIAL NOT NULL, 
	orden_produccion_id INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	creado_por_id INTEGER NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	firma_nombre VARCHAR(160), 
	firma_url VARCHAR(500), 
	foto_url VARCHAR(500), 
	observaciones TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(orden_produccion_id) REFERENCES ordenes_produccion (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(creado_por_id) REFERENCES usuarios (id)
);

-- Tabla: documentos_rechazo_llantas
CREATE TABLE IF NOT EXISTS documentos_rechazo_llantas (
	id SERIAL NOT NULL, 
	documento_id INTEGER NOT NULL, 
	llanta_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(documento_id) REFERENCES documentos_rechazo (id), 
	UNIQUE (llanta_id), 
	FOREIGN KEY(llanta_id) REFERENCES llantas_op (id)
);

-- Tabla: facturas_llantas
CREATE TABLE IF NOT EXISTS facturas_llantas (
	id SERIAL NOT NULL, 
	factura_id INTEGER NOT NULL, 
	llanta_id INTEGER NOT NULL, 
	precio NUMERIC(14, 2), 
	PRIMARY KEY (id), 
	FOREIGN KEY(factura_id) REFERENCES facturas (id), 
	UNIQUE (llanta_id), 
	FOREIGN KEY(llanta_id) REFERENCES llantas_op (id)
);

-- Tabla: fichas_trabajo
CREATE TABLE IF NOT EXISTS fichas_trabajo (
	id SERIAL NOT NULL, 
	llanta_id INTEGER NOT NULL, 
	supervisor_id INTEGER NOT NULL, 
	codigo_producto VARCHAR(60) NOT NULL, 
	diseno_original_id INTEGER NOT NULL, 
	dot VARCHAR(30) NOT NULL, 
	serial VARCHAR(60) NOT NULL, 
	banda_id INTEGER, 
	ancho_banda NUMERIC(8, 2), 
	peso_banda NUMERIC(8, 3), 
	lote_banda VARCHAR(60), 
	resultado VARCHAR(20) NOT NULL, 
	codigo_fvu VARCHAR(30), 
	puesto_rechazo_id INTEGER, 
	observaciones TEXT, 
	fecha_finalizacion TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (llanta_id), 
	FOREIGN KEY(llanta_id) REFERENCES llantas_op (id), 
	FOREIGN KEY(supervisor_id) REFERENCES usuarios (id), 
	FOREIGN KEY(diseno_original_id) REFERENCES disenos_originales (id), 
	FOREIGN KEY(banda_id) REFERENCES bandas (id), 
	FOREIGN KEY(puesto_rechazo_id) REFERENCES puestos_trabajo (id)
);

-- Tabla: remisiones_llantas
CREATE TABLE IF NOT EXISTS remisiones_llantas (
	id SERIAL NOT NULL, 
	remision_id INTEGER NOT NULL, 
	llanta_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(remision_id) REFERENCES remisiones (id), 
	UNIQUE (llanta_id), 
	FOREIGN KEY(llanta_id) REFERENCES llantas_op (id)
);

-- Tabla: consumos_materia
CREATE TABLE IF NOT EXISTS consumos_materia (
	id SERIAL NOT NULL, 
	ficha_id INTEGER NOT NULL, 
	materia_id INTEGER NOT NULL, 
	kg NUMERIC(8, 3) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(ficha_id) REFERENCES fichas_trabajo (id), 
	FOREIGN KEY(materia_id) REFERENCES materias_primas (id)
);

-- Tabla: consumos_parche
CREATE TABLE IF NOT EXISTS consumos_parche (
	id SERIAL NOT NULL, 
	ficha_id INTEGER NOT NULL, 
	parche_id INTEGER NOT NULL, 
	cantidad INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(ficha_id) REFERENCES fichas_trabajo (id), 
	FOREIGN KEY(parche_id) REFERENCES parches (id)
);

-- Seguridad: RLS sin políticas = la API REST de Supabase no tiene acceso
ALTER TABLE "bandas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "clientes" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "codigos_fvu" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "disenos_originales" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "distribuidores" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "marcas_llanta" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "materias_primas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "medidas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "motivos_rechazo_obvio" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "parches" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "plantas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "proveedores" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "puestos_trabajo" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "rines" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "sedes" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "usuarios" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "ordenes_reencauche" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "ordenes_produccion" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "ordenes_reencauche_items" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "documentos_rechazo" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "facturas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "llantas_op" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "rechazos_obvios" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "remisiones" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "documentos_rechazo_llantas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "facturas_llantas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "fichas_trabajo" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "remisiones_llantas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "consumos_materia" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "consumos_parche" ENABLE ROW LEVEL SECURITY;

-- Datos iniciales
INSERT INTO parches (referencia, activo) VALUES ('8', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO parches (referencia, activo) VALUES ('20', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO parches (referencia, activo) VALUES ('22', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO parches (referencia, activo) VALUES ('35', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO parches (referencia, activo) VALUES ('40', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO parches (referencia, activo) VALUES ('42', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO parches (referencia, activo) VALUES ('44', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO parches (referencia, activo) VALUES ('46', true) ON CONFLICT (referencia) DO NOTHING;
INSERT INTO materias_primas (nombre, unidad, activo) VALUES ('Caucho', 'kg', true) ON CONFLICT (nombre) DO NOTHING;
INSERT INTO materias_primas (nombre, unidad, activo) VALUES ('Goma', 'kg', true) ON CONFLICT (nombre) DO NOTHING;
INSERT INTO materias_primas (nombre, unidad, activo) VALUES ('Cemento', 'kg', true) ON CONFLICT (nombre) DO NOTHING;
INSERT INTO materias_primas (nombre, unidad, activo) VALUES ('Disolvente', 'kg', true) ON CONFLICT (nombre) DO NOTHING;
INSERT INTO materias_primas (nombre, unidad, activo) VALUES ('Orbicushion', 'kg', true) ON CONFLICT (nombre) DO NOTHING;

COMMIT;
