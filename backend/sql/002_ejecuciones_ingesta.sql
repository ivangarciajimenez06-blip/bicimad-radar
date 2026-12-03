-- 002 · Ejecuciones de la ingesta: una fila por cada vez que se ejecuta.
-- Sirve para saber si la ingesta funciona, cuánto tarda y cuántos datos aporta.

CREATE TABLE ejecuciones_ingesta (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    inicio                TIMESTAMPTZ NOT NULL DEFAULT now(),
    fin                   TIMESTAMPTZ,                  -- NULL mientras está en curso
    estado                TEXT NOT NULL DEFAULT 'en_curso'
                          CHECK (estado IN ('en_curso', 'correcta', 'fallida')),
    estaciones_guardadas  INTEGER CHECK (estaciones_guardadas >= 0),  -- insertadas o actualizadas
    lecturas_insertadas   INTEGER CHECK (lecturas_insertadas >= 0),   -- filas nuevas en estado_estaciones
    lecturas_duplicadas   INTEGER CHECK (lecturas_duplicadas >= 0),   -- ya existían (ON CONFLICT)
    lecturas_descartadas  INTEGER CHECK (lecturas_descartadas >= 0),  -- no pasaron la validación
    error                 TEXT,                         -- mensaje si ha fallado
    CHECK (fin IS NULL OR fin >= inicio)
);

-- Para consultar las últimas ejecuciones y buscar huecos entre ellas.
CREATE INDEX idx_ejecuciones_inicio ON ejecuciones_ingesta (inicio);
