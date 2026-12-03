"""Fixtures compartidos por todos los tests.

Reglas:
- Nada de internet: los datos salen de los JSON grabados en tests/fixtures/.
- Los tests de base de datos usan una base SEPARADA (POSTGRES_DB_TEST, p. ej. bicimad_test)
  dentro del mismo PostgreSQL de Docker. Nunca tocan la base de desarrollo.
"""

import copy
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from backend.comun.bd import conectar
from backend.comun.config import Configuracion, obtener_configuracion
from backend.comun.migrar import aplicar_migraciones
from backend.ingesta.descarga import FeedsDescargados

CARPETA_FIXTURES = Path(__file__).parent / "fixtures"
# Momento fijo de "descarga" en los tests (así los resultados no dependen del reloj).
MOMENTO_PRUEBA = datetime(2026, 12, 3, 9, 52, 30, tzinfo=UTC)


def leer_fixture(nombre: str) -> dict:
    return json.loads((CARPETA_FIXTURES / nombre).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- datos grabados


@pytest.fixture(scope="session")
def _json_grabados() -> dict[str, dict]:
    return {
        "indice": leer_fixture("gbfs.json"),
        "informacion": leer_fixture("station_information.json"),
        "estado": leer_fixture("station_status.json"),
    }


@pytest.fixture
def json_indice(_json_grabados) -> dict:
    # deepcopy: cada test recibe su propia copia y puede modificarla sin afectar a otros.
    return copy.deepcopy(_json_grabados["indice"])


@pytest.fixture
def json_informacion(_json_grabados) -> dict:
    return copy.deepcopy(_json_grabados["informacion"])


@pytest.fixture
def json_estado(_json_grabados) -> dict:
    return copy.deepcopy(_json_grabados["estado"])


# ---------------------------------------------------------------- configuración


@pytest.fixture
def config(tmp_path: Path) -> Configuracion:
    """Configuración real, pero con los datos brutos en una carpeta temporal del test."""
    return obtener_configuracion().model_copy(update={"ruta_datos_brutos": tmp_path / "raw"})


def descarga_falsa(informacion: dict, estado: dict):
    """Crea una función que sustituye a descargar_feeds y devuelve los JSON indicados."""

    def descargar(_config: Configuracion) -> FeedsDescargados:
        return FeedsDescargados(
            informacion=copy.deepcopy(informacion),
            estado=copy.deepcopy(estado),
            momento=MOMENTO_PRUEBA,
        )

    return descargar


# ---------------------------------------------------------------- base de datos de pruebas


@pytest.fixture(scope="session")
def _base_de_pruebas() -> str:
    """Crea (si hace falta) la base de pruebas, la deja vacía y aplica las migraciones."""
    config = obtener_configuracion()
    nombre = config.postgres_db_test
    if nombre == config.postgres_db:
        pytest.fail("POSTGRES_DB_TEST no puede ser la misma base que POSTGRES_DB (desarrollo)")

    try:
        # "postgres" es la base de mantenimiento que siempre existe: desde ella se crean otras.
        with conectar(base_de_datos="postgres", configuracion=config) as conexion:
            existe = conexion.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (nombre,)
            ).fetchone()
            if not existe:
                conexion.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    except psycopg.OperationalError as error:
        pytest.fail(
            f"No se puede conectar a PostgreSQL ({error}). "
            "¿Está arrancado? Ejecuta: docker compose up -d db"
        )

    with conectar(base_de_datos=nombre, configuracion=config) as conexion:
        # Empezamos siempre desde cero: se borra todo y se vuelve a migrar.
        conexion.execute("DROP SCHEMA public CASCADE")
        conexion.execute("CREATE SCHEMA public")
        aplicar_migraciones(conexion)
    return nombre


@pytest.fixture
def conexion(_base_de_pruebas: str) -> Iterator[psycopg.Connection]:
    """Conexión a la base de pruebas con las tablas vacías."""
    with conectar(base_de_datos=_base_de_pruebas) as conexion:
        conexion.execute(
            "TRUNCATE estado_estaciones, estaciones, ejecuciones_ingesta RESTART IDENTITY CASCADE"
        )
        yield conexion
