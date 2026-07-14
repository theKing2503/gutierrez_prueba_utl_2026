PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS municipios (
    id INTEGER PRIMARY KEY,
    codigo TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    nombre_normalizado TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS puestos (
    id INTEGER PRIMARY KEY,
    municipio_id INTEGER NOT NULL,
    codigo TEXT NOT NULL,
    nombre TEXT NOT NULL,
    FOREIGN KEY (municipio_id)
        REFERENCES municipios(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    UNIQUE (municipio_id, codigo)
);

CREATE TABLE IF NOT EXISTS mesas (
    id INTEGER PRIMARY KEY,
    puesto_id INTEGER NOT NULL,
    numero INTEGER NOT NULL CHECK (numero > 0),
    FOREIGN KEY (puesto_id)
        REFERENCES puestos(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    UNIQUE (puesto_id, numero)
);

CREATE TABLE IF NOT EXISTS partidos (
    id INTEGER PRIMARY KEY,
    corporacion TEXT NOT NULL
        CHECK (corporacion IN ('CA', 'SE')),
    codpar INTEGER NOT NULL,
    nombre TEXT NOT NULL,
    nombre_normalizado TEXT NOT NULL,
    UNIQUE (corporacion, codpar)
);

CREATE TABLE IF NOT EXISTS candidatos (
    id INTEGER PRIMARY KEY,
    corporacion TEXT NOT NULL
        CHECK (corporacion IN ('CA', 'SE')),
    partido_id INTEGER NOT NULL,
    codigo TEXT NOT NULL,
    nombre TEXT NOT NULL,
    nombre_normalizado TEXT NOT NULL,
    FOREIGN KEY (partido_id)
        REFERENCES partidos(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    UNIQUE (corporacion, partido_id, codigo)
);

CREATE TABLE IF NOT EXISTS resultados (
    id INTEGER PRIMARY KEY,
    mesa_id INTEGER NOT NULL,
    candidato_id INTEGER NOT NULL,
    votos INTEGER NOT NULL CHECK (votos >= 0),
    fuente TEXT NOT NULL,
    fecha_carga TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (mesa_id)
        REFERENCES mesas(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    FOREIGN KEY (candidato_id)
        REFERENCES candidatos(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    UNIQUE (mesa_id, candidato_id)
);

CREATE TABLE IF NOT EXISTS homologacion_partidos (
    codpar_ca INTEGER NOT NULL,
    codpar_se INTEGER NOT NULL,
    nombre_homologado TEXT NOT NULL,
    PRIMARY KEY (codpar_ca, codpar_se)
);

CREATE TABLE IF NOT EXISTS carga_log (
    id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL,
    fecha_inicio TEXT NOT NULL,
    fecha_fin TEXT,
    fuente TEXT NOT NULL,
    municipio TEXT,
    corporacion TEXT,
    endpoint TEXT,
    codigo_http INTEGER,
    filas_leidas INTEGER NOT NULL DEFAULT 0,
    filas_validas INTEGER NOT NULL DEFAULT 0,
    filas_insertadas INTEGER NOT NULL DEFAULT 0,
    filas_actualizadas INTEGER NOT NULL DEFAULT 0,
    filas_omitidas INTEGER NOT NULL DEFAULT 0,
    filas_error INTEGER NOT NULL DEFAULT 0,
    estado TEXT NOT NULL
        CHECK (estado IN ('INICIADA', 'OK', 'PARCIAL', 'ERROR')),
    mensaje TEXT
);

CREATE INDEX IF NOT EXISTS idx_resultados_mesa
ON resultados(mesa_id);

CREATE INDEX IF NOT EXISTS idx_resultados_candidato
ON resultados(candidato_id);

CREATE INDEX IF NOT EXISTS idx_candidatos_partido
ON candidatos(partido_id);

CREATE INDEX IF NOT EXISTS idx_puestos_municipio
ON puestos(municipio_id);

CREATE INDEX IF NOT EXISTS idx_partidos_corporacion_codpar
ON partidos(corporacion, codpar);