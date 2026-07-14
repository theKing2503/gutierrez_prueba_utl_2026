-- TAREA 3.3
-- Atribución determinística de votos Senado
--
-- Fórmula por mesa:
--
-- A_ij =
--   (votos_candidato_CA / votos_partido_CA)
--   * votos_partido_SE
--
-- Homologaciones aplicadas:
--   Alianza Verde:      CA 5  -> SE 57
--   Pacto Histórico:    CA 87 -> SE 92
--   Otros partidos:     mismo codpar CA y SE
--
-- Se excluye SOLO POR LA LISTA para obtener
-- candidatos nominales.

WITH candidatos_ca AS (
    SELECT
        r.mesa_id,
        c.id AS candidato_id,
        c.codigo AS candidato_codigo,
        c.nombre_normalizado AS candidato,
        pa.codpar AS codpar_ca,
        pa.nombre_normalizado AS partido_ca,
        r.votos AS votos_candidato_ca
    FROM resultados r
    JOIN candidatos c
        ON c.id = r.candidato_id
    JOIN partidos pa
        ON pa.id = c.partido_id
    WHERE c.corporacion = 'CA'
      AND pa.corporacion = 'CA'
      AND c.codigo <> '0'
      AND UPPER(c.nombre_normalizado) <> 'SOLO POR LA LISTA'
),
totales_ca AS (
    SELECT
        r.mesa_id,
        pa.codpar AS codpar_ca,
        SUM(r.votos) AS votos_partido_ca
    FROM resultados r
    JOIN candidatos c
        ON c.id = r.candidato_id
    JOIN partidos pa
        ON pa.id = c.partido_id
    WHERE c.corporacion = 'CA'
      AND pa.corporacion = 'CA'
    GROUP BY
        r.mesa_id,
        pa.codpar
),
totales_se AS (
    SELECT
        r.mesa_id,
        pa.codpar AS codpar_se,
        SUM(r.votos) AS votos_partido_se
    FROM resultados r
    JOIN candidatos c
        ON c.id = r.candidato_id
    JOIN partidos pa
        ON pa.id = c.partido_id
    WHERE c.corporacion = 'SE'
      AND pa.corporacion = 'SE'
    GROUP BY
        r.mesa_id,
        pa.codpar
),
atribucion_mesa AS (
    SELECT
        cca.candidato_id,
        cca.candidato_codigo,
        cca.candidato,
        cca.codpar_ca,
        cca.partido_ca,
        cca.votos_candidato_ca,
        tca.votos_partido_ca,
        tse.votos_partido_se,
        CASE
            WHEN cca.codpar_ca = 5 THEN 57
            WHEN cca.codpar_ca = 87 THEN 92
            ELSE cca.codpar_ca
        END AS codpar_se_homologado,
        (
            1.0 * cca.votos_candidato_ca
            / NULLIF(tca.votos_partido_ca, 0)
        ) * tse.votos_partido_se AS atribucion_se
    FROM candidatos_ca cca
    JOIN totales_ca tca
        ON tca.mesa_id = cca.mesa_id
       AND tca.codpar_ca = cca.codpar_ca
    JOIN totales_se tse
        ON tse.mesa_id = cca.mesa_id
       AND tse.codpar_se = CASE
            WHEN cca.codpar_ca = 5 THEN 57
            WHEN cca.codpar_ca = 87 THEN 92
            ELSE cca.codpar_ca
       END
    WHERE tca.votos_partido_ca > 0
)
SELECT
    candidato_codigo,
    candidato,
    codpar_ca,
    partido_ca,
    codpar_se_homologado,
    SUM(votos_candidato_ca) AS votos_ca_consolidados,
    ROUND(
        SUM(atribucion_se),
        2
    ) AS atribucion_se_consolidada,
    COUNT(*) AS mesas_con_aporte
FROM atribucion_mesa
GROUP BY
    candidato_id,
    candidato_codigo,
    candidato,
    codpar_ca,
    partido_ca,
    codpar_se_homologado
ORDER BY
    atribucion_se_consolidada DESC,
    votos_ca_consolidados DESC,
    candidato
LIMIT 5;
