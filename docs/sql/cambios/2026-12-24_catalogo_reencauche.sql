-- base_bandas_productos pasa a llamarse catalogo_reencauche y reemplaza a la tabla anterior.
--
-- Cómo usarlo: Supabase > SQL Editor > New query > pegar todo > Run. Una sola vez.
-- BORRA la tabla catalogo_reencauche anterior con sus filas. No borra la base nueva ni los documentos.
-- Si base_bandas_productos no existe (por ejemplo, si ya se corrió), se detiene sin borrar nada.

BEGIN;

DO $$
BEGIN
  IF to_regclass('public.base_bandas_productos') IS NULL THEN
    RAISE EXCEPTION 'No existe base_bandas_productos: no se cambió nada. ¿Ya se corrió este archivo?';
  END IF;
END $$;

DROP TABLE IF EXISTS catalogo_reencauche CASCADE;

ALTER TABLE base_bandas_productos RENAME TO catalogo_reencauche;
ALTER TABLE catalogo_reencauche
  RENAME CONSTRAINT base_bandas_productos_combinacion TO catalogo_reencauche_combinacion;
ALTER INDEX base_bandas_productos_pkey RENAME TO catalogo_reencauche_pkey;
ALTER SEQUENCE base_bandas_productos_id_seq RENAME TO catalogo_reencauche_id_seq;

COMMIT;

-- Comprobación: la fila 'confirmada' es lo que ofrece la app
SELECT estado, count(*) AS filas FROM catalogo_reencauche GROUP BY estado ORDER BY estado;
