-- =====================================================================
-- APP RNB - Esquema de base de datos para Supabase (PostgreSQL)
-- Generado desde app/models.py con scripts/generar_sql.py. No editar a mano.
--
-- Cómo usarlo: Supabase > SQL Editor > New query > pegar todo > Run.
--
-- ATENCIÓN: BORRA TODAS LAS TABLAS Y SUS DATOS, MENOS "usuarios".
-- Los usuarios se conservan, pero quedan sin cliente asignado
-- (hay que volver a asignárselo desde la app).
--
-- Tablas que crea:
--   clientes (con sus sedes)
--   catalogo_llantas, catalogo_reencauche, catalogo_fvu, catalogo_materiales
--   d1_orden_reencauche ... d6_remision
-- RLS activado en todas: la API pública de Supabase no tiene acceso,
-- solo la app y el dueño del proyecto.
-- =====================================================================

BEGIN;

-- 1. Borrar todas las tablas, menos usuarios
DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables
           WHERE schemaname = 'public' AND tablename <> 'usuarios' LOOP
    EXECUTE format('DROP TABLE IF EXISTS public.%I CASCADE', t);
  END LOOP;
END $$;
DO $$
BEGIN
  IF to_regclass('public.usuarios') IS NOT NULL THEN
    UPDATE usuarios SET cliente_id = NULL;
  END IF;
END $$;

-- 2. Crear las tablas
-- Tabla: catalogo_fvu
CREATE TABLE IF NOT EXISTS catalogo_fvu (
	codigo VARCHAR(30) NOT NULL, 
	descripcion VARCHAR(250) NOT NULL, 
	categoria VARCHAR(120), 
	PRIMARY KEY (codigo)
);

-- Tabla: catalogo_llantas
CREATE TABLE IF NOT EXISTS catalogo_llantas (
	id SERIAL NOT NULL, 
	marca VARCHAR(120) NOT NULL, 
	diseno VARCHAR(120), 
	dimension VARCHAR(60), 
	rin VARCHAR(20), 
	PRIMARY KEY (id)
);

-- Tabla: catalogo_materiales
CREATE TABLE IF NOT EXISTS catalogo_materiales (
	id SERIAL NOT NULL, 
	materia_prima VARCHAR(120) NOT NULL, 
	referencia VARCHAR(120), 
	proveedor VARCHAR(200), 
	marca VARCHAR(120), 
	costo NUMERIC(14, 2), 
	lote VARCHAR(60), 
	PRIMARY KEY (id)
);

-- Tabla: catalogo_reencauche
CREATE TABLE IF NOT EXISTS catalogo_reencauche (
	id SERIAL NOT NULL, 
	estado VARCHAR(20) NOT NULL, 
	codigo_producto VARCHAR(60) DEFAULT '' NOT NULL, 
	producto_diseno VARCHAR(120), 
	marca VARCHAR(120), 
	dimension VARCHAR(120), 
	rin VARCHAR(120), 
	tamano VARCHAR(120), 
	codigo_banda VARCHAR(60) DEFAULT '' NOT NULL, 
	banda_diseno VARCHAR(200), 
	ancho_banda NUMERIC(12, 3), 
	peso_banda_kg NUMERIC(12, 3), 
	valor_kg NUMERIC(14, 3), 
	cojin_riven_kg NUMERIC(12, 3), 
	cordon_ralen_kg NUMERIC(12, 3), 
	orbic_rimen_kg NUMERIC(12, 3), 
	cemento_renit_kg NUMERIC(12, 3), 
	observacion TEXT, 
	PRIMARY KEY (id), 
	CONSTRAINT catalogo_reencauche_combinacion UNIQUE (codigo_producto, codigo_banda)
);

-- Tabla: clientes
CREATE TABLE IF NOT EXISTS clientes (
	id SERIAL NOT NULL, 
	nit VARCHAR(30) NOT NULL, 
	nombre VARCHAR(200) NOT NULL, 
	direccion VARCHAR(200), 
	ciudad VARCHAR(120), 
	correo_contacto VARCHAR(160), 
	telefono_contacto VARCHAR(40), 
	cantidad_sedes INTEGER DEFAULT '0' NOT NULL, 
	sedes JSONB, 
	activo BOOLEAN DEFAULT true NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nit)
);

-- Tabla: usuarios
CREATE TABLE IF NOT EXISTS usuarios (
	id SERIAL NOT NULL, 
	nombre VARCHAR(120) NOT NULL, 
	email VARCHAR(160) NOT NULL, 
	password_hash VARCHAR(256) NOT NULL, 
	rol VARCHAR(40) NOT NULL, 
	cliente_id INTEGER, 
	planta VARCHAR(60), 
	activo BOOLEAN DEFAULT true NOT NULL, 
	solicitud_clave TIMESTAMP WITHOUT TIME ZONE, 
	cambiar_clave BOOLEAN, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id) ON DELETE SET NULL
);

-- Tabla: d1_orden_reencauche
CREATE TABLE IF NOT EXISTS d1_orden_reencauche (
	id SERIAL NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	rtc_id INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	sede VARCHAR(160), 
	planta VARCHAR(60), 
	cantidad_llantas INTEGER NOT NULL, 
	llantas_por_rin JSONB NOT NULL, 
	observaciones TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(rtc_id) REFERENCES usuarios (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id)
);

-- Tabla: d4_factura
CREATE TABLE IF NOT EXISTS d4_factura (
	id SERIAL NOT NULL, 
	numero_factura VARCHAR(40) NOT NULL, 
	fecha_factura DATE NOT NULL, 
	numero_op INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	llantas JSONB NOT NULL, 
	valor_total NUMERIC(14, 2), 
	observaciones TEXT, 
	creado_por_id INTEGER NOT NULL, 
	fecha_registro TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (numero_factura), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(creado_por_id) REFERENCES usuarios (id)
);

-- Tabla: d5_documento_rechazo
CREATE TABLE IF NOT EXISTS d5_documento_rechazo (
	id SERIAL NOT NULL, 
	numero_op INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	llantas JSONB NOT NULL, 
	observaciones TEXT, 
	creado_por_id INTEGER NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(creado_por_id) REFERENCES usuarios (id)
);

-- Tabla: d6_remision
CREATE TABLE IF NOT EXISTS d6_remision (
	id SERIAL NOT NULL, 
	numero_op INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	sede VARCHAR(160), 
	facturas VARCHAR(300), 
	documentos_rechazo VARCHAR(300), 
	llantas JSONB NOT NULL, 
	observaciones TEXT, 
	creado_por_id INTEGER NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	entregado_por_id INTEGER, 
	fecha_entrega TIMESTAMP WITHOUT TIME ZONE, 
	firma_nombre VARCHAR(160), 
	firma_url VARCHAR(500), 
	foto_url VARCHAR(500), 
	PRIMARY KEY (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(creado_por_id) REFERENCES usuarios (id), 
	FOREIGN KEY(entregado_por_id) REFERENCES usuarios (id)
);

-- Tabla: d2_orden_produccion
CREATE TABLE IF NOT EXISTS d2_orden_produccion (
	id SERIAL NOT NULL, 
	numero_op INTEGER NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	d1_id INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	sede VARCHAR(160) NOT NULL, 
	planta VARCHAR(60) NOT NULL, 
	distribuidor VARCHAR(160), 
	operador_id INTEGER NOT NULL, 
	tipo_servicio VARCHAR(20), 
	serie VARCHAR(60), 
	marca VARCHAR(120), 
	medida VARCHAR(60), 
	rin VARCHAR(20), 
	diseno_original VARCHAR(120), 
	banda_solicitada VARCHAR(200), 
	marca_solicitada VARCHAR(120), 
	diseno_solicitado VARCHAR(120), 
	codigo_rechazo VARCHAR(30), 
	observacion_llanta VARCHAR(250), 
	estado VARCHAR(40) DEFAULT 'Recolectada' NOT NULL, 
	fecha_ingreso_planta DATE, 
	fecha_ingreso_produccion TIMESTAMP WITHOUT TIME ZONE, 
	observaciones TEXT, 
	firma_nombre VARCHAR(160), 
	firma_url VARCHAR(500), 
	foto_url VARCHAR(500), 
	PRIMARY KEY (id), 
	FOREIGN KEY(d1_id) REFERENCES d1_orden_reencauche (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(operador_id) REFERENCES usuarios (id)
);
CREATE INDEX IF NOT EXISTS ix_d2_orden_produccion_numero_op ON d2_orden_produccion (numero_op);

-- Tabla: d3_ficha_trabajo
CREATE TABLE IF NOT EXISTS d3_ficha_trabajo (
	id SERIAL NOT NULL, 
	d2_id INTEGER NOT NULL, 
	numero_op INTEGER NOT NULL, 
	cliente_id INTEGER NOT NULL, 
	serie VARCHAR(60), 
	marca VARCHAR(120), 
	medida VARCHAR(60), 
	rin VARCHAR(20), 
	banda_solicitada VARCHAR(200), 
	diseno_original VARCHAR(120), 
	fecha_inicio TIMESTAMP WITHOUT TIME ZONE, 
	dot VARCHAR(30) NOT NULL, 
	serial VARCHAR(60) NOT NULL, 
	codigo_producto VARCHAR(60), 
	producto_diseno VARCHAR(120), 
	producto_marca VARCHAR(120), 
	banda_codigo VARCHAR(120), 
	banda_diseno VARCHAR(200), 
	ancho_banda VARCHAR(60), 
	peso_banda NUMERIC(8, 3), 
	cojin_riven_kg NUMERIC(8, 3), 
	cordon_ralen_kg NUMERIC(8, 3), 
	orbic_rimen_kg NUMERIC(8, 3), 
	cemento_renit_kg NUMERIC(8, 3), 
	lote_banda VARCHAR(60), 
	parches JSONB, 
	resultado VARCHAR(20) NOT NULL, 
	codigo_fvu VARCHAR(30), 
	observaciones TEXT, 
	supervisor_id INTEGER NOT NULL, 
	fecha_finalizacion TIMESTAMP WITHOUT TIME ZONE DEFAULT (now() AT TIME ZONE 'America/Bogota') NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (d2_id), 
	FOREIGN KEY(d2_id) REFERENCES d2_orden_produccion (id), 
	FOREIGN KEY(cliente_id) REFERENCES clientes (id), 
	FOREIGN KEY(supervisor_id) REFERENCES usuarios (id)
);

-- 3. Volver a enlazar usuarios con clientes
ALTER TABLE usuarios DROP CONSTRAINT IF EXISTS usuarios_cliente_id_fkey;
ALTER TABLE usuarios ADD CONSTRAINT usuarios_cliente_id_fkey FOREIGN KEY (cliente_id) REFERENCES clientes (id) ON DELETE SET NULL;

-- 4. Seguridad: RLS sin políticas = la API REST de Supabase no tiene acceso
ALTER TABLE "catalogo_fvu" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "catalogo_llantas" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "catalogo_materiales" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "catalogo_reencauche" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "clientes" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "usuarios" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "d1_orden_reencauche" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "d4_factura" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "d5_documento_rechazo" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "d6_remision" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "d2_orden_produccion" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "d3_ficha_trabajo" ENABLE ROW LEVEL SECURITY;

COMMIT;
