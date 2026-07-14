from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "puestos_2026.db"
OUTPUT_PATH = ROOT / "dashboard" / "data.json"

MUNICIPIOS = (
    "TUNJA",
    "PAIPA",
    "SOGAMOSO",
    "DUITAMA",
)


def fetch_all(
    connection: sqlite3.Connection,
    sql: str,
    parameters: tuple[Any, ...] = (),
) -> list[dict[str, Any]]:
    cursor = connection.execute(
        sql,
        parameters,
    )

    return [
        dict(row)
        for row in cursor.fetchall()
    ]


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(
            f"No existe la base de datos: {DB_PATH}"
        )

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    comparativo_ca = fetch_all(
        connection,
        """
        SELECT
            mu.nombre_normalizado AS municipio,
            SUM(r.votos) AS votos_ca
        FROM resultados r
        JOIN candidatos c
            ON c.id = r.candidato_id
        JOIN mesas me
            ON me.id = r.mesa_id
        JOIN puestos pu
            ON pu.id = me.puesto_id
        JOIN municipios mu
            ON mu.id = pu.municipio_id
        WHERE c.corporacion = 'CA'
        GROUP BY
            mu.id,
            mu.nombre_normalizado
        ORDER BY
            CASE mu.nombre_normalizado
                WHEN 'TUNJA' THEN 1
                WHEN 'PAIPA' THEN 2
                WHEN 'SOGAMOSO' THEN 3
                WHEN 'DUITAMA' THEN 4
                ELSE 99
            END
        """,
    )

    top_candidatos_ca = fetch_all(
        connection,
        """
        WITH votos_candidato AS (
            SELECT
                mu.nombre_normalizado AS municipio,
                c.id AS candidato_id,
                c.codigo AS candidato_codigo,
                c.nombre_normalizado AS candidato,
                pa.codpar,
                pa.nombre_normalizado AS partido,
                SUM(r.votos) AS votos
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
              AND c.codigo <> '0'
              AND UPPER(c.nombre_normalizado)
                    <> 'SOLO POR LA LISTA'
            GROUP BY
                mu.id,
                mu.nombre_normalizado,
                c.id,
                c.codigo,
                c.nombre_normalizado,
                pa.codpar,
                pa.nombre_normalizado
        ),
        ranking AS (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY municipio
                    ORDER BY
                        votos DESC,
                        candidato
                ) AS posicion
            FROM votos_candidato
        )
        SELECT
            municipio,
            posicion,
            candidato_codigo,
            candidato,
            codpar,
            partido,
            votos
        FROM ranking
        WHERE posicion <= 10
        ORDER BY
            municipio,
            posicion
        """,
    )

    lideres_se = fetch_all(
        connection,
        """
        WITH votos_partido AS (
            SELECT
                mu.nombre_normalizado AS municipio,
                pa.codpar,
                pa.nombre_normalizado AS partido,
                SUM(r.votos) AS votos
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
            GROUP BY
                mu.id,
                mu.nombre_normalizado,
                pa.codpar,
                pa.nombre_normalizado
        ),
        ranking AS (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY municipio
                    ORDER BY
                        votos DESC,
                        partido
                ) AS posicion
            FROM votos_partido
        )
        SELECT
            municipio,
            codpar,
            partido,
            votos
        FROM ranking
        WHERE posicion = 1
        ORDER BY municipio
        """,
    )

    arrastre_verde = fetch_all(
        connection,
        """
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
                pu.id AS puesto_id,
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
                pu.id
        )
        SELECT
            ca.municipio,
            ca.puesto_codigo,
            ca.puesto,
            ca.votos_ca_verde,
            COALESCE(
                se.votos_se_verde,
                0
            ) AS votos_se_verde,
            ROUND(
                1.0 * COALESCE(
                    se.votos_se_verde,
                    0
                )
                / NULLIF(
                    ca.votos_ca_verde,
                    0
                ),
                4
            ) AS ratio
        FROM votos_ca ca
        LEFT JOIN votos_se se
            ON se.municipio_id = ca.municipio_id
           AND se.puesto_id = ca.puesto_id
        ORDER BY
            ca.municipio,
            ca.puesto
        """,
    )

    payload = {
        "meta": {
            "titulo": (
                "Resultados electorales Boyacá 2026"
            ),
            "municipios": list(MUNICIPIOS),
            "corporaciones": [
                "CA",
                "SE",
            ],
            "homologacion_verde": {
                "codpar_ca": 5,
                "codpar_se": 57,
            },
        },
        "comparativo_ca": comparativo_ca,
        "top_candidatos_ca": top_candidatos_ca,
        "lideres_se": lideres_se,
        "arrastre_verde": arrastre_verde,
    }

    OUTPUT_PATH.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    connection.close()

    print(
        f"Archivo generado: {OUTPUT_PATH}"
    )
    print(
        "Municipios comparativo:",
        len(comparativo_ca),
    )
    print(
        "Candidatos top 10:",
        len(top_candidatos_ca),
    )
    print(
        "Líderes Senado:",
        len(lideres_se),
    )
    print(
        "Puestos de arrastre:",
        len(arrastre_verde),
    )


if __name__ == "__main__":
    main()
