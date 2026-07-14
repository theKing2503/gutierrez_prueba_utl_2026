from __future__ import annotations

import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "puestos_2026.db"
OUTPUT_PATH = ROOT / "viz" / "scatter_ca_se.png"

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
    SELECT
        me.id AS mesa_id,
        mu.nombre_normalizado AS municipio,
        pu.nombre AS puesto,
        me.numero AS mesa,
        SUM(
            CASE
                WHEN c.corporacion = 'CA'
                THEN r.votos
                ELSE 0
            END
        ) AS votos_ca,
        SUM(
            CASE
                WHEN c.corporacion = 'SE'
                THEN r.votos
                ELSE 0
            END
        ) AS votos_se
    FROM resultados r
    JOIN candidatos c
        ON c.id = r.candidato_id
    JOIN mesas me
        ON me.id = r.mesa_id
    JOIN puestos pu
        ON pu.id = me.puesto_id
    JOIN municipios mu
        ON mu.id = pu.municipio_id
    GROUP BY
        me.id,
        mu.nombre_normalizado,
        pu.nombre,
        me.numero
    HAVING
        SUM(
            CASE
                WHEN c.corporacion = 'CA'
                THEN r.votos
                ELSE 0
            END
        ) > 0
        AND
        SUM(
            CASE
                WHEN c.corporacion = 'SE'
                THEN r.votos
                ELSE 0
            END
        ) > 0
    ORDER BY
        mu.nombre_normalizado,
        pu.nombre,
        me.numero
    """

    dataframe = pd.read_sql_query(
        query,
        connection,
    )

    connection.close()

    if dataframe.empty:
        raise RuntimeError(
            "La consulta del scatter no devolvió datos."
        )

    return dataframe


def calculate_statistics(
    dataframe: pd.DataFrame,
) -> tuple[float, float, float]:
    x = dataframe["votos_ca"].to_numpy(
        dtype=float,
    )

    y = dataframe["votos_se"].to_numpy(
        dtype=float,
    )

    if len(x) < 2:
        raise RuntimeError(
            "Se requieren al menos dos mesas."
        )

    if np.std(x) == 0 or np.std(y) == 0:
        raise RuntimeError(
            "No existe variación suficiente "
            "para calcular Pearson y OLS."
        )

    correlation = float(
        np.corrcoef(x, y)[0, 1]
    )

    slope, intercept = np.polyfit(
        x,
        y,
        1,
    )

    return (
        correlation,
        float(slope),
        float(intercept),
    )


def create_scatter(
    dataframe: pd.DataFrame,
    correlation: float,
    slope: float,
    intercept: float,
) -> None:
    figure, axis = plt.subplots(
        figsize=(11, 8),
    )

    for municipio in MUNICIPIOS:
        subset = dataframe[
            dataframe["municipio"] == municipio
        ]

        if subset.empty:
            continue

        axis.scatter(
            subset["votos_ca"],
            subset["votos_se"],
            label=municipio,
            alpha=0.68,
            s=30,
        )

    x_min = float(
        dataframe["votos_ca"].min()
    )

    x_max = float(
        dataframe["votos_ca"].max()
    )

    regression_x = np.linspace(
        x_min,
        x_max,
        200,
    )

    regression_y = (
        slope * regression_x
        + intercept
    )

    axis.plot(
        regression_x,
        regression_y,
        linewidth=2.3,
        label="Regresión OLS",
    )

    annotation = (
        f"r de Pearson = {correlation:.3f}\n"
        f"Pendiente OLS = {slope:.3f}\n"
        f"Mesas = {len(dataframe):,}"
    )

    axis.text(
        0.03,
        0.96,
        annotation,
        transform=axis.transAxes,
        va="top",
        ha="left",
        fontsize=10,
        bbox={
            "boxstyle": "round,pad=0.5",
            "alpha": 0.85,
        },
    )

    axis.set_title(
        "Relación entre votos de Cámara y Senado por mesa",
        fontweight="bold",
        pad=16,
    )

    axis.set_xlabel(
        "Votos totales Cámara por mesa",
        fontweight="bold",
    )

    axis.set_ylabel(
        "Votos totales Senado por mesa",
        fontweight="bold",
    )

    axis.grid(
        True,
        alpha=0.25,
    )

    axis.legend(
        title="Municipio",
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

    correlation, slope, intercept = (
        calculate_statistics(
            dataframe,
        )
    )

    create_scatter(
        dataframe,
        correlation,
        slope,
        intercept,
    )

    # Formato requerido por el evaluador.
    print(
        f"r={correlation:.3f} | "
        f"pendiente={slope:.3f} | "
        f"n_mesas={len(dataframe)}"
    )


if __name__ == "__main__":
    main()
