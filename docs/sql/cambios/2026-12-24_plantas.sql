-- Plantas: usuarios y órdenes de reencauche con planta, y Medellín pasa a "Sabaneta (Medellín)".
--
-- Cómo usarlo: Supabase > SQL Editor > New query > pegar todo > Run.
-- NO BORRA DATOS. Se puede correr más de una vez sin problema.

BEGIN;

-- 1. Columnas nuevas (la app también las crea sola al arrancar)
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS planta VARCHAR(60);
ALTER TABLE d1_orden_reencauche ADD COLUMN IF NOT EXISTS planta VARCHAR(60);

-- 2. Nombre nuevo de la planta de Medellín en los documentos ya creados
UPDATE d2_orden_produccion SET planta = 'Sabaneta (Medellín)' WHERE planta = 'Medellín (Medellín)';

-- 3. Las órdenes de reencauche ya recogidas toman la planta de su orden de producción
UPDATE d1_orden_reencauche AS o
SET planta = p.planta
FROM (SELECT d1_id, MIN(planta) AS planta
      FROM d2_orden_produccion
      GROUP BY d1_id
      HAVING COUNT(DISTINCT planta) = 1) AS p
WHERE p.d1_id = o.id AND o.planta IS NULL;

COMMIT;

-- Órdenes que siguen sin planta: el coordinador o el administrador la asigna abriendo cada orden
SELECT id, fecha, cliente_id, sede FROM d1_orden_reencauche WHERE planta IS NULL ORDER BY id;
