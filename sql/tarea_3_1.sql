-- TAREA 3.1
-- Arrastre electoral Alianza Verde CA -> SE
-- Homologación obligatoria:
--   Cámara codpar = 5
--   Senado codpar = 57
--
-- Ratio:
--   votos Senado Verde / votos Cámara Verde
--
-- Unidad de análisis:
--   municipio + puesto

WITH votos_ca AS (
    SELECT
        mu.id AS municipio_id,
        mu.nombre_normalizado AS municipio,
        pu.id AS puesto_id,
        pu.codigo AS puesto_codigo,
        pu.nombre AS puesto,
        SUM(r.votos) AS votos_ca_verde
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
    WHERE c.corporacion = 'CA'
      AND pa.corporacion = 'CA'
      AND pa.codpar = 5
    GROUP BY
        mu.id,
        mu.nombre_normalizado,
        pu.id,
        pu.codigo,
        pu.nombre
),
votos_se AS (
    SELECT
        mu.id AS municipio_id,
        mu.nombre_normalizado AS municipio,
        pu.id AS puesto_id,
        pu.codigo AS puesto_codigo,
        pu.nombre AS puesto,
        SUM(r.votos) AS votos_se_verde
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
    WHERE c.corporacion = 'SE'
      AND pa.corporacion = 'SE'
      AND pa.codpar = 57
    GROUP BY
        mu.id,
        mu.nombre_normalizado,
        pu.id,
        pu.codigo,
        pu.nombre
)
SELECT
    ca.municipio,
    ca.puesto_codigo,
    ca.puesto,
    ca.votos_ca_verde,
    COALESCE(se.votos_se_verde, 0) AS votos_se_verde,
    ROUND(
        1.0 * COALESCE(se.votos_se_verde, 0)
        / NULLIF(ca.votos_ca_verde, 0),
        4
    ) AS ratio_arrastre
FROM votos_ca ca
LEFT JOIN votos_se se
    ON se.municipio_id = ca.municipio_id
   AND se.puesto_id = ca.puesto_id
ORDER BY
    ca.municipio,
    ratio_arrastre DESC,
    ca.puesto;
