from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "puestos_2026.db"
OUTPUT_PATH = ROOT / "outputs" / "evaluation_manifest.json"

META = {
    "nombre": "FERNEY DAVID GUTIERREZ SANDOVAL",
    "email": "fgutierrezs@unal.edu.co",
    "repositorio": (
        "https://github.com/theKing2503/"
        "gutierrez_prueba_utl_2026"
    ),
}

EXPECTED_MUNICIPALITIES = {
    "TUNJA": 424,
    "PAIPA": 95,
    "SOGAMOSO": 301,
    "DUITAMA": 287,
}

SQL_FILES = [
    ROOT / "sql" / "tarea_3_1.sql",
    ROOT / "sql" / "tarea_3_2.sql",
    ROOT / "sql" / "tarea_3_3.sql",
]

REQUIRED_FILES = [
    ROOT / "README.md",
    ROOT / "requirements.txt",
    ROOT / "scraper.py",
    ROOT / "scraper" / "scraper.py",
    ROOT / "db" / "schema.sql",
    ROOT / "db" / "etl.py",
    DB_PATH,
    *SQL_FILES,
    ROOT / "dashboard" / "export_data.py",
    ROOT / "dashboard" / "data.json",
    ROOT / "dashboard" / "index.html",
    ROOT / "viz" / "heatmap.py",
    ROOT / "viz" / "scatter.py",
    ROOT / "viz" / "heatmap_municipios.png",
    ROOT / "viz" / "scatter_ca_se.png",
]


def read_sql(path: Path) -> str:
    return path.read_text(
        encoding="utf-8-sig",
    )


def validate_required_files() -> dict[str, Any]:
    files = []

    for path in REQUIRED_FILES:
        exists = path.exists()

        files.append(
            {
                "archivo": str(
                    path.relative_to(ROOT)
                ).replace("\\", "/"),
                "existe": exists,
                "bytes": (
                    path.stat().st_size
                    if exists and path.is_file()
                    else 0
                ),
            }
        )

    missing = [
        item["archivo"]
        for item in files
        if not item["existe"]
    ]

    return {
        "ok": not missing,
        "faltantes": missing,
        "archivos": files,
    }


def validate_database(
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    connection.row_factory = sqlite3.Row

    counts = {}

    for table in (
        "municipios",
        "puestos",
        "mesas",
        "partidos",
        "candidatos",
        "resultados",
        "carga_log",
    ):
        counts[table] = connection.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]

    municipality_rows = connection.execute(
        """
        SELECT
            mu.nombre_normalizado AS municipio,
            COUNT(DISTINCT me.id) AS mesas
        FROM municipios mu
        JOIN puestos pu
            ON pu.municipio_id = mu.id
        JOIN mesas me
            ON me.puesto_id = pu.id
        GROUP BY
            mu.id,
            mu.nombre_normalizado
        ORDER BY
            mu.nombre_normalizado
        """
    ).fetchall()

    municipalities = {
        row["municipio"]: row["mesas"]
        for row in municipality_rows
    }

    duplicates = connection.execute(
        """
        SELECT COUNT(*)
        FROM (
            SELECT
                mesa_id,
                candidato_id,
                COUNT(*) AS cantidad
            FROM resultados
            GROUP BY
                mesa_id,
                candidato_id
            HAVING COUNT(*) > 1
        )
        """
    ).fetchone()[0]

    foreign_key_errors = len(
        connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()
    )

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    corporations = {
        row["corporacion"]: row["mesas"]
        for row in connection.execute(
            """
            SELECT
                c.corporacion,
                COUNT(DISTINCT r.mesa_id) AS mesas
            FROM resultados r
            JOIN candidatos c
                ON c.id = r.candidato_id
            GROUP BY
                c.corporacion
            ORDER BY
                c.corporacion
            """
        ).fetchall()
    }

    leading_parties = [
        dict(row)
        for row in connection.execute(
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
                GROUP BY
                    mu.id,
                    pa.id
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
            """
        ).fetchall()
    ]

    ok = (
        municipalities == EXPECTED_MUNICIPALITIES
        and counts["municipios"] == 4
        and counts["puestos"] == 73
        and counts["mesas"] == 1107
        and corporations.get("CA") == 1107
        and corporations.get("SE") == 1107
        and duplicates == 0
        and foreign_key_errors == 0
        and integrity == "ok"
    )

    return {
        "ok": ok,
        "conteos": counts,
        "municipios": municipalities,
        "corporaciones": corporations,
        "duplicados_mesa_candidato": duplicates,
        "errores_claves_foraneas": foreign_key_errors,
        "integridad": integrity,
        "partido_lider_senado": leading_parties,
        "tamano_db_bytes": DB_PATH.stat().st_size,
        "tamano_db_mb": round(
            DB_PATH.stat().st_size / (1024 * 1024),
            2,
        ),
    }


def validate_sql(
    connection: sqlite3.Connection,
) -> list[dict[str, Any]]:
    results = []

    for index, path in enumerate(
        SQL_FILES,
        start=1,
    ):
        item = {
            "reto": f"3.{index}",
            "archivo": str(
                path.relative_to(ROOT)
            ).replace("\\", "/"),
            "ok": False,
            "filas": 0,
            "columnas": [],
            "muestra": [],
            "error": None,
        }

        try:
            cursor = connection.execute(
                read_sql(path)
            )

            rows = cursor.fetchall()

            item["ok"] = True
            item["filas"] = len(rows)
            item["columnas"] = [
                column[0]
                for column in (
                    cursor.description or []
                )
            ]
            item["muestra"] = [
                dict(row)
                for row in rows[:5]
            ]

        except Exception as error:
            item["error"] = (
                f"{type(error).__name__}: {error}"
            )

        results.append(item)

    return results


def validate_dashboard() -> dict[str, Any]:
    html_path = (
        ROOT / "dashboard" / "index.html"
    )

    json_path = (
        ROOT / "dashboard" / "data.json"
    )

    html_text = html_path.read_text(
        encoding="utf-8-sig",
    )

    data = json.loads(
        json_path.read_text(
            encoding="utf-8-sig",
        )
    )

    match = re.search(
        r'<script\s+id="dashboardData"\s+'
        r'type="application/json">\s*'
        r'(.*?)'
        r'\s*</script>',
        html_text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    embedded_data = None
    embedded_error = None

    if match:
        try:
            embedded_data = json.loads(
                match.group(1)
            )
        except Exception as error:
            embedded_error = str(error)

    counts = {
        "comparativo_ca": len(
            data.get("comparativo_ca", [])
        ),
        "top_candidatos_ca": len(
            data.get("top_candidatos_ca", [])
        ),
        "lideres_se": len(
            data.get("lideres_se", [])
        ),
        "arrastre_verde": len(
            data.get("arrastre_verde", [])
        ),
    }

    required_counts = {
        "comparativo_ca": 4,
        "top_candidatos_ca": 40,
        "lideres_se": 4,
        "arrastre_verde": 73,
    }

    required_colors = (
        "#007C34",
        "#7B2D8B",
        "#1E477D",
        "#E07B00",
    )

    ok = (
        counts == required_counts
        and embedded_data is not None
        and embedded_error is None
        and "themeButton" in html_text
        and "csvButton" in html_text
        and all(
            color in html_text
            for color in required_colors
        )
        and all(
            municipality in html_text
            for municipality
            in EXPECTED_MUNICIPALITIES
        )
    )

    return {
        "ok": ok,
        "conteos": counts,
        "datos_incrustados": (
            embedded_data is not None
        ),
        "error_datos_incrustados": (
            embedded_error
        ),
        "modo_oscuro": (
            "themeButton" in html_text
        ),
        "exportar_csv": (
            "csvButton" in html_text
        ),
        "colores_obligatorios": all(
            color in html_text
            for color in required_colors
        ),
        "tamano_html_bytes": (
            html_path.stat().st_size
        ),
    }


def validate_visualizations() -> dict[str, Any]:
    heatmap_path = (
        ROOT
        / "viz"
        / "heatmap_municipios.png"
    )

    scatter_path = (
        ROOT
        / "viz"
        / "scatter_ca_se.png"
    )

    process = subprocess.run(
        [
            sys.executable,
            str(ROOT / "viz" / "scatter.py"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    output = (
        process.stdout.strip()
        or process.stderr.strip()
    )

    metric_match = re.search(
        r"r=(-?\d+(?:\.\d+)?)\s*\|\s*"
        r"pendiente=(-?\d+(?:\.\d+)?)\s*\|\s*"
        r"n_mesas=(\d+)",
        output,
    )

    metrics = None

    if metric_match:
        metrics = {
            "r": float(
                metric_match.group(1)
            ),
            "pendiente": float(
                metric_match.group(2)
            ),
            "n_mesas": int(
                metric_match.group(3)
            ),
        }

    files = {
        "heatmap_municipios.png": {
            "existe": heatmap_path.exists(),
            "bytes": (
                heatmap_path.stat().st_size
                if heatmap_path.exists()
                else 0
            ),
        },
        "scatter_ca_se.png": {
            "existe": scatter_path.exists(),
            "bytes": (
                scatter_path.stat().st_size
                if scatter_path.exists()
                else 0
            ),
        },
    }

    ok = (
        process.returncode == 0
        and metrics is not None
        and metrics["n_mesas"] == 1107
        and all(
            item["existe"]
            and item["bytes"] > 10 * 1024
            for item in files.values()
        )
    )

    return {
        "ok": ok,
        "archivos": files,
        "salida_scatter": output,
        "metricas_scatter": metrics,
        "codigo_retorno_scatter": (
            process.returncode
        ),
    }


def validate_readme() -> dict[str, Any]:
    path = ROOT / "README.md"

    text = path.read_text(
        encoding="utf-8-sig",
    )

    headings = [
        (
            "# GUTIERREZ — "
            "Prueba Técnica UTL Senado 2026"
        ),
        "## Candidato",
        "## Instalación",
        "## Pipeline de ejecución",
        "## API",
        "## Municipios en la BD",
        "## Hallazgos principales",
        "## Bonus implementados",
    ]

    heading_checks = {
        heading: text.count(heading) == 1
        for heading in headings
    }

    placeholders = (
        "[REEMPLAZAR",
        "PEGAR_AQUI",
        "TU_USUARIO",
        "TU_CORREO",
    )

    found_placeholders = [
        value
        for value in placeholders
        if value in text
    ]

    required_values = [
        META["nombre"],
        META["email"],
        META["repositorio"],
    ]

    values_check = {
        value: value in text
        for value in required_values
    }

    return {
        "ok": (
            all(heading_checks.values())
            and not found_placeholders
            and all(values_check.values())
        ),
        "encabezados": heading_checks,
        "marcadores_pendientes": (
            found_placeholders
        ),
        "datos_candidato": values_check,
    }


def main() -> None:
    print("=" * 72)
    print("GENERACIÓN DEL MANIFEST")
    print("=" * 72)

    file_validation = (
        validate_required_files()
    )

    if not DB_PATH.exists():
        raise SystemExit(
            "ERROR: no existe "
            "db/puestos_2026.db"
        )

    connection = sqlite3.connect(
        DB_PATH
    )

    connection.row_factory = (
        sqlite3.Row
    )

    try:
        database_validation = (
            validate_database(
                connection
            )
        )

        sql_validation = (
            validate_sql(
                connection
            )
        )

    finally:
        connection.close()

    dashboard_validation = (
        validate_dashboard()
    )

    visualization_validation = (
        validate_visualizations()
    )

    readme_validation = (
        validate_readme()
    )

    sql_ok = all(
        item["ok"]
        for item in sql_validation
    )

    overall_ok = all(
        [
            file_validation["ok"],
            database_validation["ok"],
            sql_ok,
            dashboard_validation["ok"],
            visualization_validation["ok"],
            readme_validation["ok"],
        ]
    )

    manifest = {
        "meta": {
            **META,
            "generado_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "version": "1.0",
        },
        "estado_general": (
            "OK"
            if overall_ok
            else "REVISAR"
        ),
        "archivos": file_validation,
        "base_datos": (
            database_validation
        ),
        "sql": sql_validation,
        "dashboard": (
            dashboard_validation
        ),
        "visualizaciones": (
            visualization_validation
        ),
        "readme": readme_validation,
    }

    OUTPUT_PATH.write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    loaded_municipalities = len(
        database_validation[
            "municipios"
        ]
    )

    print()
    print(
        f"{loaded_municipalities}/4 "
        "municipios"
    )

    for item in sql_validation:
        status = (
            "SQL OK"
            if item["ok"]
            else (
                "SQL ERROR: "
                f"{item['error']}"
            )
        )

        print(
            f"Reto {item['reto']}: "
            f"{status} | "
            f"filas={item['filas']}"
        )

    print(
        "Dashboard:",
        (
            "OK"
            if dashboard_validation["ok"]
            else "REVISAR"
        ),
    )

    print(
        "Visualizaciones:",
        (
            "OK"
            if visualization_validation["ok"]
            else "REVISAR"
        ),
    )

    print(
        "README:",
        (
            "OK"
            if readme_validation["ok"]
            else "REVISAR"
        ),
    )

    print()
    print(
        f"Manifest generado: "
        f"{OUTPUT_PATH}"
    )

    print(
        "RESULTADO FINAL:",
        (
            "ENTREGA OK"
            if overall_ok
            else "REVISAR ENTREGA"
        ),
    )

    raise SystemExit(
        0 if overall_ok else 1
    )


if __name__ == "__main__":
    main()
