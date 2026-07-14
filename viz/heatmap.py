from __future__ import annotations

import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "puestos_2026.db"
OUTPUT_PATH = ROOT / "viz" / "heatmap_municipios.png"

MUNICIPIOS = [
    "TUNJA",
    "PAIPA",
    "SOGAMOSO",
    "DUITAMA",
]


def load_data() -> pd.DataFrame:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"No existe la base de datos: {DB_PATH}"
        )

    connection = sqlite3.connect(DB_PATH)

    query = """
    WITH votos_candidato_municipio AS (
        SELECT
            mu.nombre_normalizado AS municipio,
            c.id AS candidato_id,
            c.nombre_normalizado AS candidato,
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
            c.nombre_normalizado,
            pa.nombre_normalizado
    ),
    total_municipio AS (
        SELECT
            mu.nombre_normalizado AS municipio,
            SUM(r.votos) AS total_votos_ca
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
    ),
    top_global AS (
        SELECT
            candidato_id,
            candidato,
            partido,
            SUM(votos) AS votos_totales
        FROM votos_candidato_municipio
        GROUP BY
            candidato_id,
            candidato,
            partido
        ORDER BY
            votos_totales DESC,
            candidato
        LIMIT 8
    )
    SELECT
        vcm.municipio,
        tg.candidato_id,
        tg.candidato,
        tg.partido,
        COALESCE(vcm.votos, 0) AS votos,
        tm.total_votos_ca,
        ROUND(
            100.0 * COALESCE(vcm.votos, 0)
            / NULLIF(tm.total_votos_ca, 0),
            4
        ) AS porcentaje
    FROM top_global tg
    CROSS JOIN total_municipio tm
    LEFT JOIN votos_candidato_municipio vcm
        ON vcm.candidato_id = tg.candidato_id
       AND vcm.municipio = tm.municipio
    ORDER BY
        tg.votos_totales DESC,
        tg.candidato,
        CASE tm.municipio
            WHEN 'TUNJA' THEN 1
            WHEN 'PAIPA' THEN 2
            WHEN 'SOGAMOSO' THEN 3
            WHEN 'DUITAMA' THEN 4
            ELSE 99
        END
    """

    dataframe = pd.read_sql_query(
        query,
        connection,
    )

    connection.close()

    if dataframe.empty:
        raise RuntimeError(
            "La consulta del heatmap no devolvió datos."
        )

    return dataframe


def build_matrix(
    dataframe: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str]]:
    candidate_order = (
        dataframe[
            [
                "candidato_id",
                "candidato",
                "partido",
            ]
        ]
        .drop_duplicates()
        .reset_index(drop=True)
    )

    labels = [
        f"{row.candidato}\n{row.partido}"
        for row in candidate_order.itertuples()
    ]

    matrix = dataframe.pivot_table(
        index="candidato_id",
        columns="municipio",
        values="porcentaje",
        aggfunc="sum",
        fill_value=0,
    )

    matrix = matrix.reindex(
        index=candidate_order["candidato_id"],
        columns=MUNICIPIOS,
        fill_value=0,
    )

    return matrix, labels


def create_heatmap(
    matrix: pd.DataFrame,
    labels: list[str],
) -> None:
    values = matrix.to_numpy(
        dtype=float,
    )

    figure, axis = plt.subplots(
        figsize=(13, 8),
    )

    image = axis.imshow(
        values,
        aspect="auto",
    )

    axis.set_xticks(
        np.arange(len(MUNICIPIOS)),
        labels=MUNICIPIOS,
    )

    axis.set_yticks(
        np.arange(len(labels)),
        labels=labels,
    )

    axis.set_xlabel(
        "Municipio",
        fontweight="bold",
    )

    axis.set_ylabel(
        "Candidato a Cámara",
        fontweight="bold",
    )

    axis.set_title(
        "Participación de los 8 principales candidatos a Cámara\n"
        "Porcentaje sobre el total de votos CA de cada municipio",
        fontweight="bold",
        pad=18,
    )

    axis.tick_params(
        axis="x",
        rotation=0,
    )

    axis.tick_params(
        axis="y",
        labelsize=8,
    )

    for row_index in range(values.shape[0]):
        for column_index in range(values.shape[1]):
            value = values[
                row_index,
                column_index,
            ]

            axis.text(
                column_index,
                row_index,
                f"{value:.2f}%",
                ha="center",
                va="center",
                fontsize=9,
                fontweight="bold",
            )

    colorbar = figure.colorbar(
        image,
        ax=axis,
        fraction=0.03,
        pad=0.03,
    )

    colorbar.set_label(
        "% del total municipal CA",
        rotation=90,
    )

    figure.tight_layout()

    figure.savefig(
        OUTPUT_PATH,
        dpi=180,
        bbox_inches="tight",
    )

    plt.close(figure)


def main() -> None:
    dataframe = load_data()

    matrix, labels = build_matrix(
        dataframe,
    )

    create_heatmap(
        matrix,
        labels,
    )

    print(
        f"Heatmap generado: {OUTPUT_PATH}"
    )

    print(
        f"Dimensiones: "
        f"{matrix.shape[0]} candidatos x "
        f"{matrix.shape[1]} municipios"
    )

    print(
        f"Tamaño: "
        f"{OUTPUT_PATH.stat().st_size:,} bytes"
    )


if __name__ == "__main__":
    main()
