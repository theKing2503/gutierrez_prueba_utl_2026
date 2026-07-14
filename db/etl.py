from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "puestos_2026.db"
SCHEMA_PATH = ROOT / "db" / "schema.sql"


@dataclass(frozen=True)
class ElectoralRecord:
    municipio_codigo: str
    municipio_nombre: str
    puesto_codigo: str
    puesto_nombre: str
    mesa_numero: int
    corporacion: str
    partido_codigo: int
    partido_nombre: str
    candidato_codigo: str
    candidato_nombre: str
    votos: int
    fuente: str


def normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip()
    return value.upper()


def validate_record(record: ElectoralRecord) -> None:
    required = {
        "municipio_codigo": record.municipio_codigo,
        "municipio_nombre": record.municipio_nombre,
        "puesto_codigo": record.puesto_codigo,
        "puesto_nombre": record.puesto_nombre,
        "corporacion": record.corporacion,
        "partido_nombre": record.partido_nombre,
        "candidato_codigo": record.candidato_codigo,
        "candidato_nombre": record.candidato_nombre,
        "fuente": record.fuente,
    }

    missing = [
        field
        for field, value in required.items()
        if not str(value or "").strip()
    ]

    if missing:
        raise ValueError(
            "Campos obligatorios vacíos: " + ", ".join(missing)
        )

    if record.corporacion not in {"CA", "SE"}:
        raise ValueError(
            f"Corporación inválida: {record.corporacion}"
        )

    if int(record.mesa_numero) <= 0:
        raise ValueError(
            f"Mesa inválida: {record.mesa_numero}"
        )

    if int(record.votos) < 0:
        raise ValueError(
            f"Votos negativos: {record.votos}"
        )


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute("PRAGMA busy_timeout = 5000")

    return connection


def initialize_database(
    connection: sqlite3.Connection,
) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    connection.executescript(schema)


def get_id(
    connection: sqlite3.Connection,
    query: str,
    parameters: tuple,
) -> int:
    row = connection.execute(query, parameters).fetchone()

    if row is None:
        raise RuntimeError(
            "No fue posible recuperar el identificador."
        )

    return int(row[0])


def upsert_master_data(
    connection: sqlite3.Connection,
    record: ElectoralRecord,
) -> tuple[int, int]:
    connection.execute(
        """
        INSERT INTO municipios(
            codigo,
            nombre,
            nombre_normalizado
        )
        VALUES (?, ?, ?)
        ON CONFLICT(codigo)
        DO UPDATE SET
            nombre = excluded.nombre,
            nombre_normalizado = excluded.nombre_normalizado
        """,
        (
            record.municipio_codigo,
            record.municipio_nombre,
            normalize_name(record.municipio_nombre),
        ),
    )

    municipio_id = get_id(
        connection,
        """
        SELECT id
        FROM municipios
        WHERE codigo = ?
        """,
        (record.municipio_codigo,),
    )

    connection.execute(
        """
        INSERT INTO puestos(
            municipio_id,
            codigo,
            nombre
        )
        VALUES (?, ?, ?)
        ON CONFLICT(municipio_id, codigo)
        DO UPDATE SET
            nombre = excluded.nombre
        """,
        (
            municipio_id,
            record.puesto_codigo,
            record.puesto_nombre,
        ),
    )

    puesto_id = get_id(
        connection,
        """
        SELECT id
        FROM puestos
        WHERE municipio_id = ?
          AND codigo = ?
        """,
        (
            municipio_id,
            record.puesto_codigo,
        ),
    )

    connection.execute(
        """
        INSERT INTO mesas(
            puesto_id,
            numero
        )
        VALUES (?, ?)
        ON CONFLICT(puesto_id, numero)
        DO NOTHING
        """,
        (
            puesto_id,
            int(record.mesa_numero),
        ),
    )

    mesa_id = get_id(
        connection,
        """
        SELECT id
        FROM mesas
        WHERE puesto_id = ?
          AND numero = ?
        """,
        (
            puesto_id,
            int(record.mesa_numero),
        ),
    )

    connection.execute(
        """
        INSERT INTO partidos(
            corporacion,
            codpar,
            nombre,
            nombre_normalizado
        )
        VALUES (?, ?, ?, ?)
        ON CONFLICT(corporacion, codpar)
        DO UPDATE SET
            nombre = excluded.nombre,
            nombre_normalizado = excluded.nombre_normalizado
        """,
        (
            record.corporacion,
            int(record.partido_codigo),
            record.partido_nombre,
            normalize_name(record.partido_nombre),
        ),
    )

    partido_id = get_id(
        connection,
        """
        SELECT id
        FROM partidos
        WHERE corporacion = ?
          AND codpar = ?
        """,
        (
            record.corporacion,
            int(record.partido_codigo),
        ),
    )

    connection.execute(
        """
        INSERT INTO candidatos(
            corporacion,
            partido_id,
            codigo,
            nombre,
            nombre_normalizado
        )
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(
            corporacion,
            partido_id,
            codigo
        )
        DO UPDATE SET
            nombre = excluded.nombre,
            nombre_normalizado = excluded.nombre_normalizado
        """,
        (
            record.corporacion,
            partido_id,
            record.candidato_codigo,
            record.candidato_nombre,
            normalize_name(record.candidato_nombre),
        ),
    )

    candidato_id = get_id(
        connection,
        """
        SELECT id
        FROM candidatos
        WHERE corporacion = ?
          AND partido_id = ?
          AND codigo = ?
        """,
        (
            record.corporacion,
            partido_id,
            record.candidato_codigo,
        ),
    )

    return mesa_id, candidato_id


def load_records(
    connection: sqlite3.Connection,
    records: Iterable[ElectoralRecord],
) -> dict[str, int]:
    stats = {
        "leidas": 0,
        "validas": 0,
        "insertadas": 0,
        "actualizadas": 0,
        "omitidas": 0,
        "errores": 0,
    }

    for record in records:
        stats["leidas"] += 1

        try:
            validate_record(record)
            stats["validas"] += 1

            mesa_id, candidato_id = upsert_master_data(
                connection,
                record,
            )

            existing = connection.execute(
                """
                SELECT votos
                FROM resultados
                WHERE mesa_id = ?
                  AND candidato_id = ?
                """,
                (
                    mesa_id,
                    candidato_id,
                ),
            ).fetchone()

            if existing is None:
                connection.execute(
                    """
                    INSERT INTO resultados(
                        mesa_id,
                        candidato_id,
                        votos,
                        fuente
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        mesa_id,
                        candidato_id,
                        int(record.votos),
                        record.fuente,
                    ),
                )
                stats["insertadas"] += 1
            else:
                stats["omitidas"] += 1

        except Exception:
            stats["errores"] += 1
            raise

    return stats
