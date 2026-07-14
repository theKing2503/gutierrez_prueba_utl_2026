from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from db.etl import (
    ElectoralRecord,
    connect,
    initialize_database,
    load_records,
)

ROOT = Path(__file__).resolve().parents[1]

NOMENCLATOR_PATH = ROOT / "sample_data" / "nomenclator.json"

BASE_URL = (
    "https://resultadospreccongreso2026.registraduria.gov.co"
    "/json/ACT"
)

DEFAULT_MUNICIPALITIES = (
    "TUNJA",
    "PAIPA",
    "SOGAMOSO",
    "DUITAMA",
)

ELECTION_NUMBER = {
    "SE": 1,
    "CA": 2,
}

CAMERA_CODE = {
    "SE": "0",
    "CA": "1",
}

# Nombres esenciales para los retos solicitados.
# Los códigos que todavía no estén documentados se conservan
# con un nombre técnico estable: PARTIDO <código>.
PARTY_NAMES: dict[tuple[str, int], str] = {
    ("CA", 5): "ALIANZA VERDE",
    ("SE", 57): "ALIANZA VERDE",
    ("CA", 87): "PACTO HISTORICO",
    ("SE", 92): "PACTO HISTORICO",
    ("CA", 10): "CENTRO DEMOCRATICO",
    ("SE", 10): "CENTRO DEMOCRATICO",
    ("CA", 2): "PARTIDO CONSERVADOR COLOMBIANO",
    ("SE", 2): "PARTIDO CONSERVADOR COLOMBIANO",
}

LOGGER = logging.getLogger("scraper")


@dataclass(frozen=True)
class MesaInfo:
    municipio_codigo: str
    municipio_nombre: str
    puesto_codigo: str
    puesto_nombre: str
    mesa_numero: int
    amb: str


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_positive_integer(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(str(value).strip()))
    except (TypeError, ValueError):
        return default


def build_session() -> requests.Session:
    retry = Retry(
        total=5,
        connect=5,
        read=5,
        status=5,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )

    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=10,
        pool_maxsize=10,
    )

    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    session.headers.update(
        {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "es-CO,es;q=0.9",
            "Referer": (
                "https://resultadospreccongreso2026."
                "registraduria.gov.co/"
            ),
            "User-Agent": (
                "Mozilla/5.0 "
                "(Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/138.0 Safari/537.36"
            ),
        }
    )

    return session


def load_nomenclator() -> dict[str, Any]:
    if not NOMENCLATOR_PATH.exists():
        raise FileNotFoundError(
            "No existe sample_data/nomenclator.json. "
            "Descárguelo antes de ejecutar el scraper."
        )

    with NOMENCLATOR_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if "amb" not in data:
        raise ValueError(
            "El nomenclátor no contiene la clave raíz 'amb'."
        )

    return data


def get_election_nodes(
    nomenclator: dict[str, Any],
    corporation: str,
) -> list[dict[str, Any]]:
    election_number = ELECTION_NUMBER[corporation]

    for election in nomenclator.get("amb", []):
        if int(election.get("elec", -1)) == election_number:
            nodes = election.get("ambitos", [])

            if not isinstance(nodes, list):
                raise ValueError(
                    f"Ámbitos inválidos para {corporation}."
                )

            return nodes

    raise ValueError(
        f"No se encontraron ámbitos para {corporation}."
    )


def build_node_index(
    nodes: list[dict[str, Any]],
) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}

    for node in nodes:
        try:
            result[int(node["i"])] = node
        except (KeyError, TypeError, ValueError):
            continue

    return result


def child_ids(node: dict[str, Any]) -> list[int]:
    result: list[int] = []

    for group in node.get("h", []):
        for child_id in group.get("p", []):
            try:
                result.append(int(child_id))
            except (TypeError, ValueError):
                continue

    return result


def descendants(
    start: dict[str, Any],
    node_index: dict[int, dict[str, Any]],
) -> Iterable[dict[str, Any]]:
    stack = list(reversed(child_ids(start)))
    visited: set[int] = set()

    while stack:
        node_id = stack.pop()

        if node_id in visited:
            continue

        visited.add(node_id)
        node = node_index.get(node_id)

        if node is None:
            continue

        yield node

        children = child_ids(node)
        stack.extend(reversed(children))


def find_municipality(
    nodes: list[dict[str, Any]],
    municipality_name: str,
) -> dict[str, Any]:
    expected = municipality_name.strip().upper()

    matches = [
        node
        for node in nodes
        if int(node.get("l", -1)) == 3
        and str(node.get("n", "")).strip().upper() == expected
        and str(node.get("c", "")).startswith("07")
    ]

    if not matches:
        raise ValueError(
            f"No se encontró el municipio {expected} en Boyacá."
        )

    if len(matches) > 1:
        LOGGER.warning(
            "Se encontraron varias coincidencias para %s; "
            "se usará la primera.",
            expected,
        )

    return matches[0]


def extract_mesa_number(node: dict[str, Any]) -> int:
    name = str(node.get("n", "")).strip()
    code = str(node.get("c", "")).strip()

    digits_from_name = "".join(
        character
        for character in name
        if character.isdigit()
    )

    if digits_from_name:
        return int(digits_from_name)

    if len(code) >= 6 and code[-6:].isdigit():
        return int(code[-6:])

    raise ValueError(
        f"No fue posible determinar la mesa del ámbito {code!r}."
    )


def find_parent_chain(
    target_id: int,
    node_index: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    parents: dict[int, int] = {}

    for parent_id, node in node_index.items():
        for child_id in child_ids(node):
            parents[child_id] = parent_id

    chain: list[dict[str, Any]] = []
    current_id = target_id

    while current_id in parents:
        parent_id = parents[current_id]
        parent = node_index.get(parent_id)

        if parent is None:
            break

        chain.append(parent)
        current_id = parent_id

    return chain


def list_mesas(
    nomenclator: dict[str, Any],
    corporation: str,
    municipality_name: str,
) -> list[MesaInfo]:
    """
    Obtiene los puestos del municipio y genera sus mesas.

    El nomencl?tor contiene la jerarqu?a hasta nivel 6
    (puesto). El campo 'm' del puesto indica el n?mero
    de mesas. El ?mbito de cada mesa se construye as?:

        codigo_puesto + numero_mesa_en_6_digitos
    """
    nodes = get_election_nodes(nomenclator, corporation)
    node_index = build_node_index(nodes)

    municipality = find_municipality(
        nodes,
        municipality_name,
    )

    municipality_code = str(
        municipality.get("c", "")
    ).strip()

    municipality_label = str(
        municipality.get("n", "")
    ).strip()

    puestos = [
        node
        for node in descendants(municipality, node_index)
        if int(node.get("l", -1)) == 6
    ]

    mesas: list[MesaInfo] = []

    for puesto in puestos:
        puesto_code = str(
            puesto.get("c", "")
        ).strip()

        puesto_name = str(
            puesto.get("n", "")
        ).strip()

        mesa_count = parse_positive_integer(
            puesto.get("m"),
            default=0,
        )

        if not puesto_code:
            LOGGER.warning(
                "%s %s: puesto sin c?digo: %r",
                municipality_label,
                corporation,
                puesto,
            )
            continue

        if mesa_count <= 0:
            LOGGER.warning(
                "%s %s: puesto %s sin mesas en campo m",
                municipality_label,
                corporation,
                puesto_name or puesto_code,
            )
            continue

        for mesa_number in range(1, mesa_count + 1):
            amb = (
                f"{puesto_code}"
                f"{mesa_number:06d}"
            )

            mesas.append(
                MesaInfo(
                    municipio_codigo=municipality_code,
                    municipio_nombre=municipality_label,
                    puesto_codigo=puesto_code,
                    puesto_nombre=(
                        puesto_name
                        or f"PUESTO {puesto_code}"
                    ),
                    mesa_numero=mesa_number,
                    amb=amb,
                )
            )

    unique = {
        mesa.amb: mesa
        for mesa in mesas
    }

    result = sorted(
        unique.values(),
        key=lambda item: (
            item.puesto_codigo,
            item.mesa_numero,
        ),
    )

    LOGGER.info(
        "%s %s: %d puestos y %d mesas construidas",
        municipality_label,
        corporation,
        len(puestos),
        len(result),
    )

    return result


def build_result_url(
    corporation: str,
    amb: str,
) -> str:
    return f"{BASE_URL}/{corporation}/{amb}.json"


def download_json(
    session: requests.Session,
    url: str,
    timeout: int = 45,
    max_attempts: int = 5,
) -> dict[str, Any]:
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = session.get(
                url,
                timeout=timeout,
            )

            if response.status_code == 404:
                raise FileNotFoundError(
                    f"No existe el recurso: {url}"
                )

            response.raise_for_status()

            try:
                data = response.json()
            except requests.JSONDecodeError as error:
                body_preview = response.text[:200].replace(
                    "\\n",
                    " ",
                )

                raise ValueError(
                    "Respuesta JSON inv?lida "
                    f"| HTTP={response.status_code} "
                    f"| intento={attempt}/{max_attempts} "
                    f"| contenido={body_preview!r} "
                    f"| URL={url}"
                ) from error

            if not isinstance(data, dict):
                raise ValueError(
                    f"La respuesta de {url} "
                    "no es un objeto JSON."
                )

            return data

        except FileNotFoundError:
            raise

        except (
            requests.RequestException,
            ValueError,
        ) as error:
            last_error = error

            if attempt == max_attempts:
                break

            wait_seconds = min(
                2 ** (attempt - 1),
                8,
            )

            LOGGER.warning(
                "Intento %d/%d fall? para %s. "
                "Reintentando en %d segundos: %s",
                attempt,
                max_attempts,
                url,
                wait_seconds,
                error,
            )

            time.sleep(wait_seconds)

    raise RuntimeError(
        f"No fue posible descargar JSON v?lido "
        f"despu?s de {max_attempts} intentos: {url}"
    ) from last_error



def select_camera(
    data: dict[str, Any],
    corporation: str,
) -> dict[str, Any]:
    expected_camera = CAMERA_CODE[corporation]

    for camera in data.get("camaras", []):
        if str(camera.get("cam", "")) == expected_camera:
            return camera

    raise ValueError(
        f"No se encontró la cámara {expected_camera} "
        f"para {corporation} en el ámbito {data.get('amb')}."
    )


def party_name(
    corporation: str,
    party_code: int,
) -> str:
    return PARTY_NAMES.get(
        (corporation, party_code),
        f"PARTIDO {party_code}",
    )


def candidate_full_name(
    candidate: dict[str, Any],
) -> str:
    pieces = [
        str(candidate.get("nomcan", "")).strip(),
        str(candidate.get("apecan", "")).strip(),
        str(candidate.get("nomcan2", "")).strip(),
        str(candidate.get("apecan2", "")).strip(),
    ]

    result = " ".join(
        piece
        for piece in pieces
        if piece
    ).strip()

    return result or "CANDIDATO SIN NOMBRE"


def parse_records(
    data: dict[str, Any],
    corporation: str,
    mesa: MesaInfo,
    source_url: str,
) -> list[ElectoralRecord]:
    camera = select_camera(
        data,
        corporation,
    )

    records: list[ElectoralRecord] = []

    for party_wrapper in camera.get("partotabla", []):
        party = party_wrapper.get("act", {})

        if not isinstance(party, dict):
            continue

        party_code = parse_positive_integer(
            party.get("codpar"),
            default=-1,
        )

        if party_code < 0:
            continue

        candidates = party.get("cantotabla", [])

        if not isinstance(candidates, list):
            continue

        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue

            candidate_code = str(
                candidate.get("codcan", "")
            ).strip()

            if not candidate_code:
                continue

            records.append(
                ElectoralRecord(
                    municipio_codigo=mesa.municipio_codigo,
                    municipio_nombre=mesa.municipio_nombre,
                    puesto_codigo=mesa.puesto_codigo,
                    puesto_nombre=mesa.puesto_nombre,
                    mesa_numero=mesa.mesa_numero,
                    corporacion=corporation,
                    partido_codigo=party_code,
                    partido_nombre=party_name(
                        corporation,
                        party_code,
                    ),
                    candidato_codigo=candidate_code,
                    candidato_nombre=candidate_full_name(
                        candidate
                    ),
                    votos=parse_positive_integer(
                        candidate.get("vot"),
                        default=0,
                    ),
                    fuente=source_url,
                )
            )

    return records


def create_log(
    connection,
    run_id: str,
    municipality: str,
    corporation: str,
    source: str,
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO carga_log(
            run_id,
            fecha_inicio,
            fuente,
            municipio,
            corporacion,
            endpoint,
            estado
        )
        VALUES (?, ?, ?, ?, ?, ?, 'INICIADA')
        """,
        (
            run_id,
            utc_now(),
            source,
            municipality,
            corporation,
            source,
        ),
    )

    return int(cursor.lastrowid)


def finish_log(
    connection,
    log_id: int,
    *,
    status: str,
    read_rows: int,
    valid_rows: int,
    inserted_rows: int,
    omitted_rows: int,
    error_rows: int,
    message: str,
) -> None:
    connection.execute(
        """
        UPDATE carga_log
        SET fecha_fin = ?,
            filas_leidas = ?,
            filas_validas = ?,
            filas_insertadas = ?,
            filas_omitidas = ?,
            filas_error = ?,
            estado = ?,
            mensaje = ?
        WHERE id = ?
        """,
        (
            utc_now(),
            read_rows,
            valid_rows,
            inserted_rows,
            omitted_rows,
            error_rows,
            status,
            message,
            log_id,
        ),
    )


def run_preflight(
    nomenclator: dict[str, Any],
    municipalities: list[str],
) -> int:
    total = 0

    print("\nPREFLIGHT — mesas encontradas")
    print("-" * 60)

    for municipality in municipalities:
        counts: dict[str, int] = {}

        for corporation in ("CA", "SE"):
            mesas = list_mesas(
                nomenclator,
                corporation,
                municipality,
            )
            counts[corporation] = len(mesas)

        total += max(counts.values(), default=0)

        print(
            f"{municipality:<12} "
            f"CA={counts.get('CA', 0):>4} "
            f"SE={counts.get('SE', 0):>4}"
        )

    print("-" * 60)
    print(f"Total aproximado de mesas: {total}")

    return 0


def scrape_municipality(
    connection,
    session: requests.Session,
    nomenclator: dict[str, Any],
    municipality: str,
    delay: float,
) -> dict[str, int]:
    municipality_stats = {
        "mesas": 0,
        "descargas": 0,
        "insertadas": 0,
        "omitidas": 0,
        "errores": 0,
    }

    for corporation in ("CA", "SE"):
        mesas = list_mesas(
            nomenclator,
            corporation,
            municipality,
        )

        LOGGER.info(
            "%s %s: %d mesas detectadas",
            municipality,
            corporation,
            len(mesas),
        )

        for position, mesa in enumerate(mesas, start=1):
            url = build_result_url(
                corporation,
                mesa.amb,
            )

            run_id = uuid.uuid4().hex
            log_id = create_log(
                connection,
                run_id,
                municipality,
                corporation,
                url,
            )
            connection.commit()

            LOGGER.info(
                "[%s %s] Mesa %d/%d | %s | mesa %d",
                municipality,
                corporation,
                position,
                len(mesas),
                mesa.puesto_nombre,
                mesa.mesa_numero,
            )

            try:
                data = download_json(
                    session,
                    url,
                )

                records = parse_records(
                    data,
                    corporation,
                    mesa,
                    url,
                )

                with connection:
                    stats = load_records(
                        connection,
                        records,
                    )

                    finish_log(
                        connection,
                        log_id,
                        status="OK",
                        read_rows=stats["leidas"],
                        valid_rows=stats["validas"],
                        inserted_rows=stats["insertadas"],
                        omitted_rows=stats["omitidas"],
                        error_rows=stats["errores"],
                        message="Carga completada.",
                    )

                municipality_stats["mesas"] += 1
                municipality_stats["descargas"] += 1
                municipality_stats["insertadas"] += stats[
                    "insertadas"
                ]
                municipality_stats["omitidas"] += stats[
                    "omitidas"
                ]

            except FileNotFoundError as error:
                municipality_stats["errores"] += 1

                with connection:
                    finish_log(
                        connection,
                        log_id,
                        status="PARCIAL",
                        read_rows=0,
                        valid_rows=0,
                        inserted_rows=0,
                        omitted_rows=0,
                        error_rows=1,
                        message=str(error),
                    )

                LOGGER.warning("%s", error)

            except Exception as error:
                municipality_stats["errores"] += 1

                with connection:
                    finish_log(
                        connection,
                        log_id,
                        status="ERROR",
                        read_rows=0,
                        valid_rows=0,
                        inserted_rows=0,
                        omitted_rows=0,
                        error_rows=1,
                        message=str(error),
                    )

                LOGGER.exception(
                    "Error procesando %s",
                    url,
                )

            if delay > 0:
                time.sleep(delay)

    return municipality_stats


def parse_arguments(
    arguments: list[str] | None = None,
) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Extrae resultados electorales de Cámara y Senado "
            "para municipios de Boyacá."
        )
    )

    parser.add_argument(
        "--municipios",
        nargs="+",
        default=list(DEFAULT_MUNICIPALITIES),
        help=(
            "Municipios a procesar. "
            "Por defecto: TUNJA PAIPA SOGAMOSO DUITAMA."
        ),
    )

    parser.add_argument(
        "--preflight",
        action="store_true",
        help=(
            "Muestra el conteo de mesas sin descargar "
            "resultados."
        ),
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=0.05,
        help=(
            "Pausa en segundos entre solicitudes. "
            "Valor predeterminado: 0.05."
        ),
    )

    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Muestra logs detallados.",
    )

    return parser.parse_args(arguments)


def main(
    arguments: list[str] | None = None,
) -> int:
    args = parse_arguments(arguments)

    logging.basicConfig(
        level=(
            logging.DEBUG
            if args.verbose
            else logging.INFO
        ),
        format=(
            "%(asctime)s | %(levelname)s | %(message)s"
        ),
        datefmt="%H:%M:%S",
    )

    municipalities = [
        municipality.strip().upper()
        for municipality in args.municipios
        if municipality.strip()
    ]

    invalid = sorted(
        set(municipalities)
        - set(DEFAULT_MUNICIPALITIES)
    )

    if invalid:
        LOGGER.warning(
            "Municipios fuera del alcance principal: %s",
            ", ".join(invalid),
        )

    try:
        nomenclator = load_nomenclator()

        if args.preflight:
            return run_preflight(
                nomenclator,
                municipalities,
            )

        connection = connect()
        initialize_database(connection)

        # Homologación obligatoria del reto 3.1.
        with connection:
            connection.execute(
                """
                INSERT INTO homologacion_partidos(
                    codpar_ca,
                    codpar_se,
                    nombre_homologado
                )
                VALUES (5, 57, 'ALIANZA VERDE')
                ON CONFLICT(codpar_ca, codpar_se)
                DO UPDATE SET
                    nombre_homologado =
                        excluded.nombre_homologado
                """
            )

        session = build_session()

        global_stats = {
            "mesas": 0,
            "descargas": 0,
            "insertadas": 0,
            "omitidas": 0,
            "errores": 0,
        }

        for municipality in municipalities:
            LOGGER.info(
                "Iniciando municipio %s",
                municipality,
            )

            stats = scrape_municipality(
                connection,
                session,
                nomenclator,
                municipality,
                max(0.0, args.delay),
            )

            for key in global_stats:
                global_stats[key] += stats[key]

            LOGGER.info(
                (
                    "%s terminado | mesas=%d | "
                    "insertadas=%d | omitidas=%d | errores=%d"
                ),
                municipality,
                stats["mesas"],
                stats["insertadas"],
                stats["omitidas"],
                stats["errores"],
            )

        session.close()
        connection.close()

        print("\nRESUMEN")
        print("-" * 60)

        for key, value in global_stats.items():
            print(f"{key:<12}: {value}")

        return 0 if global_stats["errores"] == 0 else 1

    except Exception:
        LOGGER.exception("El scraper terminó con error.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
