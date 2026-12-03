-- 001 · Estaciones: datos fijos de cada estación (vienen de station_information).
-- Una fila por estación. Se actualiza con "upsert" en cada ingesta.
-- station_id mantiene el nombre de GBFS para que se vea de dónde sale.

CREATE TABLE estaciones (
    station_id          TEXT PRIMARY KEY,               -- id de GBFS (texto, p. ej. '1406')
    nombre              TEXT NOT NULL CHECK (nombre <> ''),
    direccion           TEXT,                           -- puede no existir en el feed
    latitud             DOUBLE PRECISION NOT NULL
                        CHECK (latitud BETWEEN 40.30 AND 40.65),     -- dentro de Madrid
    longitud            DOUBLE PRECISION NOT NULL
                        CHECK (longitud BETWEEN -3.90 AND -3.50),    -- dentro de Madrid
    capacidad           INTEGER NOT NULL CHECK (capacidad >= 0),
    fecha_alta          TIMESTAMPTZ NOT NULL DEFAULT now(),  -- primera vez que la vimos
    fecha_actualizacion TIMESTAMPTZ NOT NULL DEFAULT now()   -- último cambio real de sus datos
);
