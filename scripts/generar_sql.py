"""Genera docs/sql/esquema_supabase.sql a partir de los modelos de la app.

Ejecutar después de cambiar app/models.py:  python scripts/generar_sql.py
Así el SQL que se corre en Supabase siempre coincide con el código.
"""
import os
import sys

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_URL", "sqlite://")  # solo para cargar los modelos

from app import db  # noqa: E402
from app import models  # noqa: E402,F401

DESTINO = os.path.join(os.path.dirname(__file__), "..", "docs", "sql", "esquema_supabase.sql")
DIALECTO = postgresql.dialect()

ENCABEZADO = """-- =====================================================================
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
"""


def sql(elemento):
    return str(elemento.compile(dialect=DIALECTO)).strip() + ";"


def main():
    partes = [ENCABEZADO, "BEGIN;\n"]
    partes.append("-- 1. Borrar todas las tablas, menos usuarios")
    partes.append("""DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables
           WHERE schemaname = 'public' AND tablename <> 'usuarios' LOOP
    EXECUTE format('DROP TABLE IF EXISTS public.%I CASCADE', t);
  END LOOP;
END $$;""")
    partes.append("""DO $$
BEGIN
  IF to_regclass('public.usuarios') IS NOT NULL THEN
    UPDATE usuarios SET cliente_id = NULL;
  END IF;
END $$;
""")
    partes.append("-- 2. Crear las tablas")
    for tabla in db.metadata.sorted_tables:
        partes.append(f"-- Tabla: {tabla.name}")
        partes.append(sql(CreateTable(tabla, if_not_exists=True)))
        for indice in tabla.indexes:
            partes.append(sql(CreateIndex(indice, if_not_exists=True)))
        partes.append("")

    partes.append("-- 3. Volver a enlazar usuarios con clientes")
    partes.append("ALTER TABLE usuarios DROP CONSTRAINT IF EXISTS usuarios_cliente_id_fkey;")
    partes.append("ALTER TABLE usuarios ADD CONSTRAINT usuarios_cliente_id_fkey "
                  "FOREIGN KEY (cliente_id) REFERENCES clientes (id) ON DELETE SET NULL;\n")

    partes.append("-- 4. Seguridad: RLS sin políticas = la API REST de Supabase no tiene acceso")
    for tabla in db.metadata.sorted_tables:
        partes.append(f'ALTER TABLE "{tabla.name}" ENABLE ROW LEVEL SECURITY;')
    partes.append("\nCOMMIT;\n")

    with open(DESTINO, "w", encoding="utf-8") as f:
        f.write("\n".join(partes))
    print(f"{len(db.metadata.sorted_tables)} tablas -> {os.path.normpath(DESTINO)}")


if __name__ == "__main__":
    main()
