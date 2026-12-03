"""Aplica las migraciones SQL de backend/sql/ en orden.

Una migración es un archivo SQL numerado (001_..., 002_...) que cambia la estructura
de la base de datos. La tabla `migraciones` guarda cuáles se han aplicado ya, así que
ejecutar este script varias veces es seguro: solo aplica las nuevas.

Uso (desde la raíz del repositorio):
    python -m backend.comun.migrar
"""

import logging
import re
from pathlib import Path

import psycopg

from backend.comun.bd import conectar
from backend.comun.config import obtener_configuracion
from backend.comun.logs import configurar_logs

CARPETA_SQL = Path(__file__).resolve().parent.parent / "sql"
# Solo archivos con el formato NNN_nombre.sql
PATRON_MIGRACION = re.compile(r"^\d{3}_[a-z0-9_]+\.sql$")
# Número arbitrario para el "candado" de PostgreSQL: evita que dos procesos migren a la vez.
CANDADO_MIGRACIONES = 20260101

log = logging.getLogger(__name__)


def listar_migraciones(carpeta: Path = CARPETA_SQL) -> list[Path]:
    """Devuelve los archivos de migración ordenados por su número."""
    return sorted(p for p in carpeta.glob("*.sql") if PATRON_MIGRACION.match(p.name))


def aplicar_migraciones(conexion: psycopg.Connection, carpeta: Path = CARPETA_SQL) -> list[str]:
    """Aplica las migraciones pendientes y devuelve los nombres de las aplicadas."""
    with conexion.transaction():
        conexion.execute("SELECT pg_advisory_xact_lock(%s)", (CANDADO_MIGRACIONES,))
        conexion.execute(
            """
            CREATE TABLE IF NOT EXISTS migraciones (
                nombre      TEXT PRIMARY KEY,
                aplicada_en TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        filas = conexion.execute("SELECT nombre FROM migraciones").fetchall()
        ya_aplicadas = {fila[0] for fila in filas}

        aplicadas = []
        for archivo in listar_migraciones(carpeta):
            if archivo.name in ya_aplicadas:
                continue
            log.info("Aplicando migración %s", archivo.name)
            # Cada migración va en su propio "savepoint": si una falla, no se aplica a medias
            # y la transacción entera se deshace.
            with conexion.transaction():
                conexion.execute(archivo.read_text(encoding="utf-8"))
                conexion.execute("INSERT INTO migraciones (nombre) VALUES (%s)", (archivo.name,))
            aplicadas.append(archivo.name)
    return aplicadas


def main() -> None:
    configurar_logs(obtener_configuracion().log_level)
    with conectar() as conexion:
        aplicadas = aplicar_migraciones(conexion)
    if aplicadas:
        log.info("Migraciones aplicadas: %s", ", ".join(aplicadas))
    else:
        log.info("No hay migraciones pendientes: la base de datos está al día.")


if __name__ == "__main__":
    main()
