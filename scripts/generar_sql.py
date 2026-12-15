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
from app.seed import MATERIAS_PRIMAS, PARCHES  # noqa: E402

DESTINO = os.path.join(os.path.dirname(__file__), "..", "docs", "sql", "esquema_supabase.sql")
DIALECTO = postgresql.dialect()

ENCABEZADO = """-- =====================================================================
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
"""


def sql(elemento):
    return str(elemento.compile(dialect=DIALECTO)).strip() + ";"


def literal(v):
    return "'" + str(v).replace("'", "''") + "'"


def main():
    partes = [ENCABEZADO, "BEGIN;\n"]
    for tabla in db.metadata.sorted_tables:
        doc = (tabla.description or tabla.name)
        partes.append(f"-- Tabla: {doc}")
        partes.append(sql(CreateTable(tabla, if_not_exists=True)))
        for indice in tabla.indexes:
            partes.append(sql(CreateIndex(indice, if_not_exists=True)))
        partes.append("")

    partes.append("-- Seguridad: RLS sin políticas = la API REST de Supabase no tiene acceso")
    for tabla in db.metadata.sorted_tables:
        partes.append(f'ALTER TABLE "{tabla.name}" ENABLE ROW LEVEL SECURITY;')
    partes.append("")

    partes.append("-- Datos iniciales")
    for ref in PARCHES:
        partes.append(f"INSERT INTO parches (referencia, activo) VALUES ({literal(ref)}, true) "
                      "ON CONFLICT (referencia) DO NOTHING;")
    for nombre in MATERIAS_PRIMAS:
        partes.append(f"INSERT INTO materias_primas (nombre, unidad, activo) VALUES "
                      f"({literal(nombre)}, 'kg', true) ON CONFLICT (nombre) DO NOTHING;")
    partes.append("\nCOMMIT;\n")

    with open(DESTINO, "w", encoding="utf-8") as f:
        f.write("\n".join(partes))
    print(f"{len(db.metadata.sorted_tables)} tablas -> {os.path.normpath(DESTINO)}")


if __name__ == "__main__":
    main()
