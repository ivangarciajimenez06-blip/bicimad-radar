-- 003 · Estado de las estaciones: una fila por estación y lectura (vienen de station_status).
-- Es la tabla que crece: guarda la historia de bicis y anclajes de cada estación.

CREATE TABLE estado_estaciones (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    station_id           TEXT NOT NULL REFERENCES estaciones (station_id),
    bicis_disponibles    INTEGER NOT NULL CHECK (bicis_disponibles >= 0),
    anclajes_disponibles INTEGER NOT NULL CHECK (anclajes_disponibles >= 0),
    bicis_averiadas      INTEGER NOT NULL CHECK (bicis_averiadas >= 0),
    anclajes_averiados   INTEGER NOT NULL CHECK (anclajes_averiados >= 0),
    instalada            BOOLEAN NOT NULL,              -- is_installed
    alquilando           BOOLEAN NOT NULL,              -- is_renting
    devolviendo          BOOLEAN NOT NULL,              -- is_returning
    last_reported        TIMESTAMPTZ NOT NULL,          -- cuándo informó la estación (del feed)
    descargado_en        TIMESTAMPTZ NOT NULL,          -- cuándo lo descargamos nosotros
    ejecucion_id         BIGINT NOT NULL REFERENCES ejecuciones_ingesta (id),

    -- Sin duplicados: una estación no puede tener dos lecturas con el mismo last_reported.
    -- Si el feed no ha cambiado, la siguiente descarga trae la misma lectura y se ignora.
    -- Además, el índice que crea esta restricción sirve para buscar "por estación y fecha".
    CONSTRAINT uq_estado_estacion_lectura UNIQUE (station_id, last_reported)
);

-- Para consultas por fecha de descarga de todo el sistema (p. ej. "lecturas recientes").
CREATE INDEX idx_estado_descargado_en ON estado_estaciones (descargado_en);
-- Para contar las lecturas de cada ejecución.
CREATE INDEX idx_estado_ejecucion ON estado_estaciones (ejecucion_id);
