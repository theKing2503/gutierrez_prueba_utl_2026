-- TAREA 3.2
-- Dominancia extrema
--
-- Identifica mesas donde un candidato concentra
-- más del 60% de los votos de su partido.
--
-- Se excluye el registro técnico:
--   codigo = '0' / SOLO POR LA LISTA

WITH votos_partido_mesa AS (
    SELECT
        r.mesa_id,
        pa.id AS partido_id,
        c.corporacion,
        SUM(r.votos) AS votos_partido
    FROM resultados r
    JOIN candidatos c
        ON c.id = r.candidato_id
    JOIN partidos pa
        ON pa.id = c.partido_id
    GROUP BY
        r.mesa_id,
        pa.id,
        c.corporacion
),
concentracion AS (
    SELECT
        mu.nombre_normalizado AS municipio,
        pu.codigo AS puesto_codigo,
        pu.nombre AS puesto,
        me.numero AS mesa,
        c.corporacion,
        pa.codpar,
        pa.nombre_normalizado AS partido,
        c.codigo AS candidato_codigo,
        c.nombre_normalizado AS candidato,
        r.votos AS votos_candidato,
        vpm.votos_partido,
        1.0 * r.votos
            / NULLIF(vpm.votos_partido, 0) AS proporcion
    FROM resultados r
    JOIN candidatos c
        ON c.id = r.candidato_id
    JOIN partidos pa
        ON pa.id = c.partido_id
    JOIN mesas me
        ON me.id = r.mesa_id
    JOIN puestos pu
        ON pu.id = me.puesto_id
    JOIN municipios mu
        ON mu.id = pu.municipio_id
    JOIN votos_partido_mesa vpm
        ON vpm.mesa_id = r.mesa_id
       AND vpm.partido_id = pa.id
       AND vpm.corporacion = c.corporacion
    WHERE c.codigo <> '0'
      AND UPPER(c.nombre_normalizado) <> 'SOLO POR LA LISTA'
      AND vpm.votos_partido > 0
)
SELECT
    municipio,
    puesto_codigo,
    puesto,
    mesa,
    corporacion,
    codpar,
    partido,
    candidato_codigo,
    candidato,
    votos_candidato,
    votos_partido,
    ROUND(proporcion, 4) AS proporcion,
    ROUND(proporcion * 100.0, 2) AS porcentaje_partido
FROM concentracion
WHERE proporcion > 0.60
ORDER BY
    proporcion DESC,
    municipio,
    puesto,
    mesa,
    corporacion,
    partido,
    candidato;
